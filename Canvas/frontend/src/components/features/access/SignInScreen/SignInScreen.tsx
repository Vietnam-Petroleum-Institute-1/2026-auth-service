import { withBasePath } from '@/utils/base-path';

const ERROR_MESSAGES: Record<string, string> = {
  account: 'Tài khoản chưa được cấp quyền truy cập.',
  unavailable: 'Chưa kết nối được dịch vụ đăng nhập. Vui lòng thử lại sau ít phút.',
};
const FALLBACK_ERROR = 'Đăng nhập chưa hoàn tất. Vui lòng thử lại.';

type SignInScreenProps = {
  authError: string | null;
  onSignIn: () => void;
};

// The shared sign-in page for every VPI web app: the full logo and one button, nothing else.
export function SignInScreen({ authError, onSignIn }: SignInScreenProps) {
  const message = authError ? (ERROR_MESSAGES[authError] ?? FALLBACK_ERROR) : null;
  return (
    <main className="relative isolate grid min-h-dvh place-items-center bg-white px-4 py-8">
      <div aria-hidden className="absolute inset-0 -z-10 hidden overflow-hidden sm:block">
        <div
          className="absolute inset-0 scale-105 bg-cover bg-[60%_center] blur-md"
          style={{ backgroundImage: `url(${withBasePath('/sign-in-backdrop.jpg')})` }}
        />
        <div className="absolute inset-0 bg-gradient-to-br from-[#020817]/55 to-[#0b652d]/45" />
      </div>
      <section
        aria-labelledby="sign-in-title"
        className="flex w-full flex-col items-center gap-8 rounded-3xl bg-white px-2 py-6 sm:max-w-[420px] sm:px-10 sm:pb-10 sm:pt-12 sm:shadow-[0_32px_64px_-24px_rgba(2,8,23,0.45)]"
      >
        <h1 id="sign-in-title" className="sr-only">
          Đăng nhập
        </h1>
        {/* eslint-disable-next-line @next/next/no-img-element -- a fixed public asset; next/image would not add basePath */}
        <img
          src={withBasePath('/vpi-logo.png')}
          alt="PetroVietnam – Viện Dầu khí Việt Nam"
          width={200}
          height={200}
          className="size-[180px] object-contain sm:size-[200px]"
        />
        {message && (
          <p
            role="alert"
            className="w-full rounded-xl bg-red-50 px-4 py-3 text-center text-sm text-red-800"
          >
            {message}
          </p>
        )}
        <button
          type="button"
          onClick={onSignIn}
          className="inline-flex h-[52px] w-full items-center justify-center gap-2.5 rounded-xl bg-[#0b652d] text-base font-semibold text-white shadow-[0_10px_24px_-12px_rgba(11,101,45,0.7)] transition-colors hover:bg-[#09521f] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0b652d]"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden>
            <rect x="2" y="2" width="9.5" height="9.5" fill="#f25022" />
            <rect x="12.5" y="2" width="9.5" height="9.5" fill="#7fba00" />
            <rect x="2" y="12.5" width="9.5" height="9.5" fill="#00a4ef" />
            <rect x="12.5" y="12.5" width="9.5" height="9.5" fill="#ffb900" />
          </svg>
          Đăng nhập tài khoản
        </button>
      </section>
    </main>
  );
}
