import { useCallback, useEffect, useRef } from 'react';

import { useCanvasStore } from '../store/canvas.store';
import {
  CanvasToHostMessage,
  allowedOrigins,
  envelope,
  parseHostMessage,
} from '../utils/host-bridge-protocol';

/**
 * Canvas side of the iframe bridge. Only active when embedded; only accepts messages from the
 * parent window on an allow-listed origin, and only posts to that origin (never '*').
 */
export function useHostBridge(enabled: boolean, ready: boolean) {
  const hostOrigin = useRef<string | null>(null);

  const post = useCallback(
    (message: CanvasToHostMessage) => {
      if (!enabled || typeof window === 'undefined' || window.parent === window) return;
      const origin = hostOrigin.current ?? allowedOrigins()[0];
      window.parent.postMessage(envelope(message), origin);
    },
    [enabled],
  );

  useEffect(() => {
    if (!enabled) return;
    const origins = allowedOrigins();
    const onMessage = (event: MessageEvent) => {
      if (event.source !== window.parent || !origins.includes(event.origin)) return;
      const message = parseHostMessage(event.data);
      if (!message) return;
      hostOrigin.current = event.origin;
      if (message.type === 'host:theme' || (message.type === 'host:ready' && message.payload.theme)) {
        const theme = message.payload.theme;
        if (theme) useCanvasStore.getState().setTheme(theme);
      }
      if (message.type === 'host:resize-request' || message.type === 'host:ready') {
        post({
          type: 'canvas:resize',
          payload: { width: window.innerWidth, height: window.innerHeight },
        });
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [enabled, post]);

  useEffect(() => {
    if (!enabled || !ready) return;
    const { session, canvasId } = useCanvasStore.getState();
    post({ type: 'canvas:ready', payload: { appId: session?.appId ?? '', canvasId } });
    const observer = new ResizeObserver(() =>
      post({ type: 'canvas:resize', payload: { width: window.innerWidth, height: window.innerHeight } }),
    );
    observer.observe(document.body);
    return () => observer.disconnect();
  }, [enabled, ready, post]);

  return { post };
}
