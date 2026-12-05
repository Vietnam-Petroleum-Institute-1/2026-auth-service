import { describe, expect, it } from 'vitest';

import { BRIDGE_SOURCE, BRIDGE_VERSION, envelope, parseCanvasMessage, parseHostMessage } from './host-bridge-protocol';

describe('host bridge protocol', () => {
  it('accepts allow-listed host messages wrapped in the envelope', () => {
    const message = envelope({ type: 'host:theme', payload: { theme: 'blueprint' } });
    expect(parseHostMessage(message)).toEqual({ type: 'host:theme', payload: { theme: 'blueprint' } });
  });

  it.each([
    ['unknown type', { source: BRIDGE_SOURCE, version: BRIDGE_VERSION, type: 'host:eval', payload: {} }],
    ['wrong source', { source: 'other', version: BRIDGE_VERSION, type: 'host:ready', payload: {} }],
    ['wrong version', { source: BRIDGE_SOURCE, version: 2, type: 'host:ready', payload: {} }],
    ['bad theme', { source: BRIDGE_SOURCE, version: BRIDGE_VERSION, type: 'host:theme', payload: { theme: 'javascript:alert(1)' } }],
    ['missing payload', { source: BRIDGE_SOURCE, version: BRIDGE_VERSION, type: 'host:ready' }],
    ['plain string', 'host:ready'],
    ['null', null],
  ])('rejects %s', (_label, data) => {
    expect(parseHostMessage(data)).toBeNull();
  });

  it('does not accept canvas-side events as host messages and vice versa', () => {
    const fromCanvas = envelope({ type: 'canvas:ready', payload: { appId: 'operations', canvasId: null } });
    expect(parseHostMessage(fromCanvas)).toBeNull();
    expect(parseCanvasMessage(fromCanvas)?.type).toBe('canvas:ready');
    expect(parseCanvasMessage(envelope({ type: 'host:ready', payload: { hostName: 'x' } }))).toBeNull();
  });
});
