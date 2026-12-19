import { z } from "zod";

export const credentialsSchema = z.object({
  username_or_email: z.string().min(1, "Enter your username or email address"),
  password: z.string().min(1, "Enter your password"),
});

export const totpSchema = z.object({
  totp_code: z
    .string()
    .regex(/^\d{6}$/, "Enter the 6-digit code from your authenticator app"),
});

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password"),
    new_password: z.string().min(10, "Use at least 10 characters"),
    confirm_password: z.string().min(1, "Confirm the new password"),
  })
  .refine((value) => value.new_password === value.confirm_password, {
    path: ["confirm_password"],
    message: "The new passwords do not match",
  });

export type Credentials = z.infer<typeof credentialsSchema>;
export type TotpChallenge = z.infer<typeof totpSchema>;
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;
