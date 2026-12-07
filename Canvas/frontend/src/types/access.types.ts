export interface AccessIdentity {
  userId: string;
  displayName: string;
  email: string;
  platformAdmin: boolean;
}

export interface AuthConfig {
  mode: 'demo' | 'entra';
  loginUrl: string;
}
