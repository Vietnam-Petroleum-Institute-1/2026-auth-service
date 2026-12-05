import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { SignInScreen } from './SignInScreen';

describe('SignInScreen', () => {
  it('shows only the full logo and the sign-in button', () => {
    const onSignIn = vi.fn();
    render(<SignInScreen authError={null} onSignIn={onSignIn} />);
    expect(
      screen.getByRole('img', { name: 'PetroVietnam – Viện Dầu khí Việt Nam' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Đăng nhập tài khoản' }));
    expect(onSignIn).toHaveBeenCalledOnce();
  });

  it('tells a person whose account HRM has not activated that access is missing', () => {
    render(<SignInScreen authError="account" onSignIn={() => undefined} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Tài khoản chưa được cấp quyền truy cập.');
  });

  it('falls back to a retry message for any other sign-in failure', () => {
    render(<SignInScreen authError="1" onSignIn={() => undefined} />);
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Đăng nhập chưa hoàn tất. Vui lòng thử lại.',
    );
  });
});
