// @screen REC-01 — patient search and registration forms.
import { z } from "zod";

const optionalText = z.string().trim().max(180).optional().or(z.literal(""));

export const patientSearchSchema = z.object({
  q: z.string().trim().min(3, "Enter at least 3 characters to search"),
});

export const registerPatientSchema = z
  .object({
    full_name: z.string().trim().min(1, "Enter the patient's full name").max(180),
    gender: z.enum(["M", "F", "O"]),
    date_of_birth: z
      .string()
      .regex(/^\d{4}-\d{2}-\d{2}$/, "Use YYYY-MM-DD for date of birth")
      .optional()
      .or(z.literal("")),
    estimated_age: z.string().optional().or(z.literal("")),
    father_name: optionalText,
    guardian_name: optionalText,
    guardian_relation: optionalText,
    city: optionalText,
    mobile: z
      .string()
      .regex(/^\d{11}$/, "Enter 11 digits for a Pakistani mobile number")
      .optional()
      .or(z.literal("")),
    cnic: z
      .string()
      .regex(/^\d{5}-?\d{7}-?\d$/, "Enter a 13-digit CNIC")
      .optional()
      .or(z.literal("")),
    duplicate_confirmed: z.boolean(),
  })
  .refine((value) => value.date_of_birth !== "" || value.estimated_age !== "", {
    path: ["date_of_birth"],
    message: "Enter a date of birth or an estimated age",
  });

export const breakGlassSchema = z.object({
  reason: z.string().trim().min(10, "State the clinical reason for this access"),
});

export type PatientSearchValues = z.infer<typeof patientSearchSchema>;
export type RegisterPatientValues = z.infer<typeof registerPatientSchema>;
export type BreakGlassValues = z.infer<typeof breakGlassSchema>;

export function toCreateRequest(values: RegisterPatientValues, branchId: string) {
  return {
    branch_id: branchId,
    full_name: values.full_name,
    gender: values.gender,
    date_of_birth: values.date_of_birth || null,
    estimated_age: values.estimated_age ? Number(values.estimated_age) : null,
    father_name: values.father_name || null,
    guardian_name: values.guardian_name || null,
    guardian_relation: values.guardian_relation || null,
    city: values.city || null,
    mobile: values.mobile || null,
    cnic: values.cnic || null,
  };
}
