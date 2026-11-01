from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require_admin
from app.api.serializers import d
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.models import AuditLog, PricingRule, User
from app.repositories.audit import record_audit
from app.repositories.settings import active_pricing_rule, get_setting, set_setting
from app.services.pricing_service.calc import PricingRuleData

router = APIRouter(tags=["settings"])


@router.get("/settings")
def read_settings(db: Session = Depends(get_db), settings: Settings = Depends(get_settings), _: User = Depends(get_current_user)):
    rule, _data = active_pricing_rule(db)
    return {
        "matching": get_setting(db, "matching"),
        "costs": get_setting(db, "costs"),
        "new_products": get_setting(db, "new_products"),
        "pricing_rule": None
        if rule is None
        else {
            "mode": "margin" if rule.target_gross_margin is not None else "markup",
            "percent": d((rule.target_gross_margin if rule.target_gross_margin is not None else rule.markup_on_cost) * 100),
            "rounding_step": d(rule.rounding_step),
            "max_cost_variation_pct": d(rule.max_cost_variation * 100) if rule.max_cost_variation is not None else None,
        },
        "ai_configured": bool(settings.anthropic_api_key),
        "ai_model": settings.anthropic_model,
    }


class SettingsIn(BaseModel):
    matching: dict | None = None
    costs: dict | None = None
    new_products: dict | None = None


@router.put("/settings")
def write_settings(body: SettingsIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if body.matching is not None:
        try:
            high, medium, gap = float(body.matching["high"]), float(body.matching["medium"]), float(body.matching.get("ambiguity_gap", 0.05))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(422, "Umbrales inválidos.") from None
        if not (0.5 <= medium < high <= 0.99) or not (0 <= gap <= 0.3):
            raise HTTPException(422, "Los umbrales deben cumplir 0,50 ≤ medio < alto ≤ 0,99.")
        set_setting(db, "matching", {"high": high, "medium": medium, "ambiguity_gap": gap}, user.id)
    if body.costs is not None:
        set_setting(db, "costs", {"vat_is_cost": bool(body.costs.get("vat_is_cost"))}, user.id)
    if body.new_products is not None:
        prefix = str(body.new_products.get("code_prefix", "PD")).strip()
        if not prefix.isalpha() or len(prefix) > 10:
            raise HTTPException(422, "El prefijo de código solo admite letras (máximo 10).")
        inv = str(body.new_products.get("inventory_control", "SI")).upper()
        if inv not in ("SI", "NO"):
            raise HTTPException(422, "Inventariable debe ser SI o NO.")
        set_setting(db, "new_products", {"code_prefix": prefix, "category": str(body.new_products.get("category", "1 Productos")), "inventory_control": inv}, user.id)
    record_audit(db, "settings.updated", user_id=user.id, details={"sections": [k for k, v in body.model_dump().items() if v is not None]}, ip_address=client_ip(request))
    return read_settings(db, get_settings(), user)


class RuleIn(BaseModel):
    mode: str  # margin | markup
    percent: str
    rounding_step: str | None = None
    max_cost_variation_pct: str | None = None


def _pct(v: str | None) -> Decimal | None:
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v).replace(",", ".")) / 100
    except InvalidOperation:
        raise HTTPException(422, f"Porcentaje inválido: {v}") from None


@router.put("/settings/pricing-rule")
def write_rule(body: RuleIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    pct = _pct(body.percent)
    if pct is None or body.mode not in ("margin", "markup"):
        raise HTTPException(422, "Indica el tipo de regla y el porcentaje.")
    rounding = None
    if body.rounding_step not in (None, ""):
        try:
            rounding = Decimal(str(body.rounding_step))
        except InvalidOperation:
            raise HTTPException(422, "Redondeo inválido.") from None
    try:
        data = PricingRuleData(
            target_gross_margin=pct if body.mode == "margin" else None,
            markup_on_cost=pct if body.mode == "markup" else None,
            rounding_step=rounding,
            max_cost_variation=_pct(body.max_cost_variation_pct),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    for old in db.scalars(select(PricingRule).where(PricingRule.is_active.is_(True))):
        old.is_active = False
    db.add(PricingRule(scope="global", target_gross_margin=data.target_gross_margin, markup_on_cost=data.markup_on_cost, rounding_step=data.rounding_step, max_cost_variation=data.max_cost_variation, is_active=True))
    db.commit()
    record_audit(db, "pricing_rule.updated", user_id=user.id, details=body.model_dump(), ip_address=client_ip(request))
    return read_settings(db, get_settings(), user)


@router.get("/history")
def history(page: int = Query(1, ge=1), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.user_id).order_by(AuditLog.created_at.desc())
    total = db.scalar(select(func.count()).select_from(AuditLog))
    rows = db.execute(q.offset((page - 1) * 50).limit(50)).all()
    return {
        "total": total,
        "page": page,
        "results": [
            {"id": a.id, "action": a.action, "user": name, "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details, "created_at": a.created_at.isoformat()}
            for a, name in rows
        ],
    }
