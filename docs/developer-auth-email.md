# Developer account email setup

The developer portal uses Resend for email verification and password recovery. The API never returns verification or reset tokens to the browser.

## 1. Configure Resend

1. Create a Resend account.
2. Add a sending domain you control and complete the DNS verification Resend requests.
3. Create an API key with permission to send email.
4. Choose a sender address on that verified domain, for example `MedAI Developers <developers@your-verified-domain.example>`.

Do not use an example domain as the sender. Resend will reject mail from a domain that has not been verified.

## 2. Configure the Render API service

Set these environment variables on the `medical-ai-api` Render service:

- `RESEND_API_KEY`: the Resend API key (secret; never put it in the frontend).
- `RESEND_FROM_EMAIL`: the verified sender address.
- `DEVELOPER_PORTAL_URL`: `https://medical-ai-web.onrender.com` or the final verified custom domain.
- `DEVELOPER_VERIFICATION_TOKEN_MINUTES`: `60`.
- `DEVELOPER_PASSWORD_RESET_TOKEN_MINUTES`: `30`.
- `DEVELOPER_REGISTRATION_LIMIT_PER_HOUR`: `5`.
- `DEVELOPER_LOGIN_ATTEMPTS_PER_15_MINUTES`: `10`.
- `DEVELOPER_PASSWORD_RESET_ATTEMPTS_PER_15_MINUTES`: `5`.
- `DEVELOPER_EMAIL_VERIFICATION_ATTEMPTS_PER_15_MINUTES`: `5`.

The API service must have its Redis connection configured. In production, developer authentication endpoints fail closed with HTTP 503 if Redis is unavailable.

## 3. Database rollout

The developer auth token table and email verification field are SQLAlchemy models. Before enabling this feature on an existing production database, apply `migrations/001_developer_email_auth.sql`, which creates `developer_auth_tokens` and adds `developer_accounts.email_verified` and `developer_accounts.session_version` with safe defaults. Do not rely on `create_all` to alter an existing table.

## 4. Behaviour

- Registration creates an unverified account and sends a one-time verification link.
- Verification links expire after 60 minutes and can only be used once.
- Unverified accounts cannot sign in.
- Password reset links expire after 30 minutes and can only be used once.
- Password reset responses do not reveal whether an email address belongs to an account.
- Raw verification/reset tokens are stored only as SHA-256 hashes.
- Resend and password reset endpoints have separate Redis-backed rate limits.

Email delivery is not enabled until the Resend key and verified sender are configured. Never paste the Resend API key into source control or a public frontend variable.
