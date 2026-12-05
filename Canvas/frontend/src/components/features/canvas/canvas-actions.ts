import { createContext, useContext } from 'react';

import { ComponentType } from '@/types/api.types';

export interface CanvasActions {
  canEdit: boolean;
  refresh: (widgetId: string) => void;
  askAbout: (widgetId: string) => void;
  changeType: (widgetId: string, type: ComponentType) => void;
  explain: (widgetId: string) => void;
  duplicate: (widgetId: string) => void;
  remove: (widgetId: string) => void;
}

export const CanvasActionsContext = createContext<CanvasActions | null>(null);

export function useCanvasActions(): CanvasActions {
  const actions = useContext(CanvasActionsContext);
  if (!actions) throw new Error('useCanvasActions must be used inside CanvasActionsContext');
  return actions;
}
