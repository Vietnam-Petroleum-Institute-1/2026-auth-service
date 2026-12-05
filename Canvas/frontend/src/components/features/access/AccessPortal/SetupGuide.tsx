export function SetupGuide() {
  return (
    <section className="access-panel access-guide">
      <h2>Connect Microsoft Entra ID</h2>
      <p>
        Azure AD is now Microsoft Entra ID. Register the shared sign-in service first; keep document
        rules inside each app.
      </p>
      <ol>
        <li>
          <h3>Register the application</h3>
          <p>
            Open{' '}
            <a href="https://entra.microsoft.com" target="_blank" rel="noreferrer">
              Microsoft Entra admin center
            </a>
            . Select Identity → Applications → App registrations → New registration. Name it
            “VPInsights Canvas” and select accounts in this organizational directory only.
          </p>
        </li>
        <li>
          <h3>Add the server callback</h3>
          <p>
            Under Authentication, add a <strong>Web</strong> platform with redirect URI{' '}
            <code>http://localhost:8000/api/v1/auth/callback</code>. The backend handles sign-in.
            Use authorization code flow; leave implicit grant disabled.
          </p>
        </li>
        <li>
          <h3>Copy the application settings</h3>
          <p>
            Copy Directory (tenant) ID and Application (client) ID from Overview. Under Certificates
            & secrets, create a client secret and copy its <strong>Value</strong> into the backend
            environment file. Keep it out of the frontend.
          </p>
        </li>
        <li>
          <h3>Choose the first administrator</h3>
          <p>
            Open Identity → Users → your user → Overview. Copy the user’s Object ID into{' '}
            <code>PLATFORM_ADMIN_OIDS</code>. This administrator manages services; grant a service
            role separately to work with documents.
          </p>
        </li>
        <li>
          <h3>Enable Microsoft sign-in</h3>
          <p>
            In <code>backend/.env</code>, set <code>AUTH_MODE=entra</code>,{' '}
            <code>ENTRA_TENANT_ID</code>, <code>ENTRA_CLIENT_ID</code>,{' '}
            <code>ENTRA_CLIENT_SECRET</code> and a random <code>JWT_SECRET_KEY</code> of at least 32
            characters. Restart the backend and sign in here.
          </p>
        </li>
        <li>
          <h3>Delegate one app at a time</h3>
          <p>
            Ask each user to sign in once. Grant a service administrator in Service access. That
            administrator grants viewer or analyst access for their app. Owners and service
            administrators share documents from Document sharing.
          </p>
        </li>
      </ol>
      <p>
        For production, use HTTPS and host the frontend and API on the same site. Configure the
        exact production callback and frontend address. Other apps must enforce these permissions in
        their own backend before their registry entry is used as an access gate.
      </p>
      <a
        href="https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app"
        target="_blank"
        rel="noreferrer"
      >
        Microsoft application registration guide
      </a>
    </section>
  );
}
