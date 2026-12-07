import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '@/services/api.client';
import { authService } from '@/services/auth.service';

import { SignInGate, safeReturnTo } from './SignInGate';

let search = new URLSearchParams();
const basePath = vi.hoisted(() => ({ isServedUnderPath: true }));
vi.mock('next/navigation', () => ({ useSearchParams: () => search }));
vi.mock('@/utils/base-path', async (load) => ({
  ...(await load<typeof import('@/utils/base-path')>()),
  get isServedUnderPath() {
    return basePath.isServedUnderPath;
  },
}));

const LAUNCH = '/api/v1/auth/launch/hrm?challenge=abc&state=xyz';
const signedOut = new ApiError(401, 'Sign in.', 'SESSION_REQUIRED');

beforeEach(() => {
  search = new URLSearchParams();
  basePath.isServedUnderPath = true;
  vi.spyOn(authService, 'config').mockResolvedValue({ mode: 'entra', loginUrl: '' });
  vi.spyOn(authService, 'continueTo').mockImplementation(() => undefined);
  vi.spyOn(authService, 'login').mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('safeReturnTo', () => {
  it('keeps only a linked app launch step', () => {
    expect(safeReturnTo(LAUNCH)).toBe(LAUNCH);
    expect(safeReturnTo('https://evil.example/api/v1/auth/launch/hrm?x=1')).toBe('');
    expect(safeReturnTo('/api/v1/auth/launch/hrm?x=\\evil')).toBe('');
    expect(safeReturnTo('/admin')).toBe('');
    expect(safeReturnTo(null)).toBe('');
  });
});

describe('SignInGate', () => {
  it('sends a signed-in visitor back to the app that asked for sign-in', async () => {
    search = new URLSearchParams({ returnTo: LAUNCH });
    vi.spyOn(authService, 'me').mockResolvedValue({
      userId: 'u1',
      displayName: 'Phương',
      email: '',
      platformAdmin: false,
    });
    render(<SignInGate />);
    expect(screen.getByRole('status')).toHaveTextContent('Đang kiểm tra phiên đăng nhập…');
    await waitFor(() => expect(authService.continueTo).toHaveBeenCalledWith(LAUNCH));
  });

  it('sends a signed-in visitor with no app to the portal', async () => {
    search = new URLSearchParams({ returnTo: '//evil.example' });
    vi.spyOn(authService, 'me').mockResolvedValue({
      userId: 'u1',
      displayName: 'Phương',
      email: '',
      platformAdmin: false,
    });
    render(<SignInGate />);
    await waitFor(() => expect(authService.continueTo).toHaveBeenCalledWith(''));
  });

  it('stays put when this app is the site root, so there is no portal to go to', async () => {
    basePath.isServedUnderPath = false;
    vi.spyOn(authService, 'me').mockResolvedValue({
      userId: 'u1',
      displayName: 'Phương',
      email: '',
      platformAdmin: false,
    });
    render(<SignInGate />);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Bạn đã đăng nhập.'));
    expect(authService.continueTo).not.toHaveBeenCalled();
  });

  it('shows the sign-in page and keeps the app to return to', async () => {
    search = new URLSearchParams({ returnTo: LAUNCH });
    vi.spyOn(authService, 'me').mockRejectedValue(signedOut);
    render(<SignInGate />);
    fireEvent.click(await screen.findByRole('button', { name: 'Đăng nhập tài khoản' }));
    expect(authService.login).toHaveBeenCalledWith(LAUNCH);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows why the last sign-in did not finish', async () => {
    search = new URLSearchParams({ authError: 'account' });
    vi.spyOn(authService, 'me').mockRejectedValue(signedOut);
    render(<SignInGate />);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Tài khoản chưa được cấp quyền truy cập.',
    );
  });

  it('says so when the sign-in service cannot be reached', async () => {
    vi.spyOn(authService, 'me').mockRejectedValue(new ApiError(502, 'Bad gateway'));
    render(<SignInGate />);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Chưa kết nối được dịch vụ đăng nhập.',
    );
  });

  it('uses the development account when the backend runs in demo mode', async () => {
    vi.spyOn(authService, 'config').mockResolvedValue({ mode: 'demo', loginUrl: '' });
    vi.spyOn(authService, 'me').mockRejectedValue(signedOut);
    const demo = vi.spyOn(authService, 'demoLogin').mockResolvedValue(undefined);
    render(<SignInGate />);
    fireEvent.click(await screen.findByRole('button', { name: 'Đăng nhập tài khoản' }));
    expect(demo).toHaveBeenCalledWith('demo.admin');
    await waitFor(() => expect(authService.continueTo).toHaveBeenCalledWith(''));
    expect(authService.login).not.toHaveBeenCalled();
  });
});
