import { PasswordForm } from "../settings/password-form";
import { TwoFactorForm } from "../settings/two-factor-form";

export default function AccountPage() {
  return (
    <>
      <h2>Account settings</h2>
      <PasswordForm />
      <TwoFactorForm />
    </>
  );
}
