export interface AccessIdentity {
  userId: string;
  displayName: string;
  email: string;
  platformAdmin: boolean;
}
export type ServiceRole = 'viewer' | 'analyst' | 'service_admin';
export interface ManagedService {
  serviceId: string;
  name: string;
  launchUrl: string;
  enabled: boolean;
  role: ServiceRole | null;
  canManage: boolean;
  supportsDocuments: boolean;
}
export interface ServiceMember {
  userId: string;
  displayName: string;
  role: ServiceRole;
}
export interface DocumentGrant {
  userId: string;
  permission: 'viewer' | 'editor';
}
export interface AccessPage<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
export interface AuditEntry {
  id: string;
  actorId: string;
  action: string;
  resource: string;
  value: string;
  createdAt: string;
}
export interface AuthConfig {
  mode: 'demo' | 'entra';
  loginUrl: string;
}

export interface AccessSessionState {
  sessionId: string;
  userId: string;
  expiresAt: string;
  idleExpiresAt: string;
}
export interface AccessSession extends AccessSessionState {
  createdAt: string;
  lastSeenAt: string;
  clientLabel: string;
  isCurrent: boolean;
  active: boolean;
  revokedAt: string | null;
  revocationReason: string | null;
  serviceIds: string[];
}
