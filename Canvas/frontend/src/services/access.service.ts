import {
  AccessIdentity,
  AccessPage,
  AuditEntry,
  DocumentGrant,
  ManagedService,
  ServiceMember,
  ServiceRole,
} from '../types/access.types';

import { apiFetch } from './api.client';

const root = '/api/v1/access';
const encode = encodeURIComponent;
export const accessService = {
  services: (offset = 0): Promise<AccessPage<ManagedService>> =>
    apiFetch(`${root}/services?limit=20&offset=${offset}`),
  users: (offset = 0): Promise<AccessPage<AccessIdentity>> =>
    apiFetch(`${root}/users?limit=20&offset=${offset}`),
  members: (serviceId: string, offset = 0): Promise<AccessPage<ServiceMember>> =>
    apiFetch(`${root}/services/${encode(serviceId)}/members?limit=20&offset=${offset}`),
  putMember: (serviceId: string, userId: string, role: ServiceRole): Promise<ServiceMember> =>
    apiFetch(`${root}/services/${encode(serviceId)}/members/${encode(userId)}`, {
      method: 'PUT',
      body: JSON.stringify({ role }),
    }),
  removeMember: (serviceId: string, userId: string): Promise<void> =>
    apiFetch(`${root}/services/${encode(serviceId)}/members/${encode(userId)}`, {
      method: 'DELETE',
    }),
  putService: (
    serviceId: string,
    body: Pick<ManagedService, 'name' | 'launchUrl' | 'enabled'>,
  ): Promise<ManagedService> =>
    apiFetch(`${root}/services/${encode(serviceId)}`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  grants: (canvasId: string, offset = 0): Promise<AccessPage<DocumentGrant>> =>
    apiFetch(`/api/v1/canvases/${encode(canvasId)}/grants?limit=20&offset=${offset}`),
  putGrant: (
    canvasId: string,
    userId: string,
    permission: DocumentGrant['permission'],
  ): Promise<DocumentGrant> =>
    apiFetch(`/api/v1/canvases/${encode(canvasId)}/grants/${encode(userId)}`, {
      method: 'PUT',
      body: JSON.stringify({ permission }),
    }),
  removeGrant: (canvasId: string, userId: string): Promise<void> =>
    apiFetch(`/api/v1/canvases/${encode(canvasId)}/grants/${encode(userId)}`, { method: 'DELETE' }),
  audit: (offset = 0): Promise<AccessPage<AuditEntry>> =>
    apiFetch(`${root}/audit?limit=20&offset=${offset}`),
};
