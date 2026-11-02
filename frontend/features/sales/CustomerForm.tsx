"use client";

import { useState } from "react";

export const ID_TYPE_OPTIONS = [
  { value: "CC", label: "Cédula de ciudadanía (CC)" },
  { value: "NIT", label: "NIT" },
  { value: "CE", label: "Cédula de extranjería (CE)" },
  { value: "PP", label: "Pasaporte" },
  { value: "TI", label: "Tarjeta de identidad (TI)" },
  { value: "PEP", label: "PEP" },
  { value: "NUIP", label: "NUIP" },
];

export type CustomerFormValue = { id_type: string; id_number: string; name: string; phone: string; email: string; address: string; city: string };

export const emptyCustomer = (hint?: Partial<CustomerFormValue>): CustomerFormValue => ({
  id_type: hint?.id_type || "CC",
  id_number: hint?.id_number || "",
  name: hint?.name || "",
  phone: hint?.phone || "",
  email: hint?.email || "",
  address: "",
  city: "",
});

/** Campos de un cliente. `lockId` impide cambiar el documento (al editar). */
export function CustomerFields({ value, onChange, lockId = false, idPrefix = "cf" }: { value: CustomerFormValue; onChange: (v: CustomerFormValue) => void; lockId?: boolean; idPrefix?: string }) {
  const set = (k: keyof CustomerFormValue) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => onChange({ ...value, [k]: e.target.value });
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div>
        <label className="label" htmlFor={`${idPrefix}-type`}>Tipo de documento</label>
        <select id={`${idPrefix}-type`} className="field" value={value.id_type} onChange={set("id_type")} disabled={lockId}>
          {ID_TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </div>
      <div>
        <label className="label" htmlFor={`${idPrefix}-num`}>Número de documento</label>
        <input id={`${idPrefix}-num`} className="field font-mono" inputMode="numeric" value={value.id_number} onChange={set("id_number")} disabled={lockId} required />
      </div>
      <div className="sm:col-span-2">
        <label className="label" htmlFor={`${idPrefix}-name`}>Nombre o razón social</label>
        <input id={`${idPrefix}-name`} className="field" value={value.name} onChange={set("name")} required />
      </div>
      <div>
        <label className="label" htmlFor={`${idPrefix}-phone`}>Teléfono (opcional)</label>
        <input id={`${idPrefix}-phone`} className="field" inputMode="tel" value={value.phone} onChange={set("phone")} />
      </div>
      <div>
        <label className="label" htmlFor={`${idPrefix}-email`}>Correo (opcional)</label>
        <input id={`${idPrefix}-email`} className="field" type="email" value={value.email} onChange={set("email")} />
      </div>
      <div>
        <label className="label" htmlFor={`${idPrefix}-addr`}>Dirección (opcional)</label>
        <input id={`${idPrefix}-addr`} className="field" value={value.address} onChange={set("address")} />
      </div>
      <div>
        <label className="label" htmlFor={`${idPrefix}-city`}>Ciudad (opcional)</label>
        <input id={`${idPrefix}-city`} className="field" value={value.city} onChange={set("city")} />
      </div>
    </div>
  );
}

export function useCustomerForm(hint?: Partial<CustomerFormValue>) {
  return useState<CustomerFormValue>(() => emptyCustomer(hint));
}
