import { CanvasDocument, CanvasResponse, CanvasSummary, Page } from '../types/api.types';

import { apiFetch } from './api.client';

export const canvasesService = {
  list: (limit = 20, offset = 0): Promise<Page<CanvasSummary>> =>
    apiFetch<Page<CanvasSummary>>(`/api/v1/canvases?limit=${limit}&offset=${offset}`),
  get: (canvasId: string): Promise<CanvasResponse> =>
    apiFetch<CanvasResponse>(`/api/v1/canvases/${encodeURIComponent(canvasId)}`),
  create: (title: string, document: CanvasDocument): Promise<CanvasResponse> =>
    apiFetch<CanvasResponse>('/api/v1/canvases', {
      method: 'POST',
      body: JSON.stringify({ title, document }),
    }),
  replace: (
    canvasId: string,
    title: string,
    version: number,
    document: CanvasDocument,
  ): Promise<CanvasResponse> =>
    apiFetch<CanvasResponse>(`/api/v1/canvases/${encodeURIComponent(canvasId)}`, {
      method: 'PUT',
      body: JSON.stringify({ title, version, document }),
    }),
  remove: (canvasId: string): Promise<void> =>
    apiFetch<void>(`/api/v1/canvases/${encodeURIComponent(canvasId)}`, { method: 'DELETE' }),
};
