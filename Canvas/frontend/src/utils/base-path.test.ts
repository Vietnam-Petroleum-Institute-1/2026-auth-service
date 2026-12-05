import { describe, expect, it } from 'vitest';

import { withBasePath } from './base-path';

describe('withBasePath', () => {
  it('leaves root paths unchanged when the app runs at the site root', () => {
    expect(withBasePath('/vpi-logo.png')).toBe('/vpi-logo.png');
  });
});
