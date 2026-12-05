import { QueryExecution, QueryPlan } from '../types/api.types';

import { apiFetch } from './api.client';

export const queryService = {
  run: (queryPlan: QueryPlan): Promise<QueryExecution> =>
    apiFetch<QueryExecution>('/api/v1/query-runs', {
      method: 'POST',
      body: JSON.stringify({ queryPlan }),
    }),
};
