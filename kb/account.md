# Account and Security — Nimbus Notes

## Password reset

Click "Forgot password" on the sign-in page. A reset link is emailed within two minutes and is valid for one hour. If the email does not arrive, check spam, then confirm you are using the address the account was created with.

Reset links can only be used once. Requesting a new link invalidates any previous one.

## Two-factor authentication

Enable 2FA from Settings → Security. We support authenticator apps (TOTP) such as Google Authenticator, 1Password, and Authy. SMS-based 2FA is not supported for security reasons.

When you enable 2FA you are shown ten single-use recovery codes. Store these somewhere safe. If you lose both your authenticator device and your recovery codes, account recovery requires identity verification and takes 3-5 business days.

## Changing your email address

Settings → Account → Email. A confirmation link is sent to the new address. The change takes effect once confirmed. Your old address remains valid for sign-in until confirmation completes.

## Deleting your account

Settings → Account → Delete account. Deletion is immediate and permanent. All notes, workspaces, and attachments are removed from our production systems at once, and purged from backups within 30 days.

Deleting your account does not automatically cancel a paid subscription — cancel your subscription first, or you will continue to be billed.

## Sessions and devices

Settings → Security → Active sessions shows every device signed in to your account, with location and last-active time. You can revoke any session individually or sign out everywhere.

## Data export

Settings → Account → Export data produces a ZIP containing all your notes as Markdown files plus attachments. Exports are generated asynchronously and emailed as a download link within 24 hours. Links expire after 7 days.
