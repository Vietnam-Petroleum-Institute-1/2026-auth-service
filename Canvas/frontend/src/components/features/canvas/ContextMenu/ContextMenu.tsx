'use client';

import { useEffect, useRef } from 'react';

import { cn } from '@/utils/cn';

export interface MenuItem {
  key: string;
  label: string;
  hint?: string;
  danger?: boolean;
  disabled?: boolean;
  onSelect: () => void;
}

export interface MenuSection {
  heading?: string;
  items: MenuItem[];
}

interface ContextMenuProps {
  position: { x: number; y: number };
  sections: MenuSection[];
  onClose: () => void;
  label: string;
}

export function ContextMenu({ position, sections, onClose, label }: ContextMenuProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    ref.current?.querySelector<HTMLButtonElement>('button:not(:disabled)')?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const buttons = Array.from(ref.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') ?? []);
        const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
        const next = event.key === 'ArrowDown' ? index + 1 : index - 1;
        buttons[(next + buttons.length) % buttons.length]?.focus();
      }
    };
    const onPointer = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) onClose();
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('pointerdown', onPointer);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('pointerdown', onPointer);
    };
  }, [onClose]);

  const left = Math.min(position.x, (typeof window !== 'undefined' ? window.innerWidth : 1200) - 248);
  const top = Math.min(position.y, (typeof window !== 'undefined' ? window.innerHeight : 800) - 360);

  return (
    <div
      ref={ref}
      role="menu"
      aria-label={label}
      className="fixed z-50 w-60 rounded-md border border-plate-edge bg-plate py-1 shadow-lg"
      style={{ left, top }}
    >
      {sections.map((section, i) => (
        <div key={section.heading ?? i} className={cn(i > 0 && 'mt-1 border-t border-grid pt-1')}>
          {section.heading && (
            <p className="px-3 pt-1 pb-0.5 font-mono text-[10px] tracking-wider text-ink-muted uppercase">
              {section.heading}
            </p>
          )}
          {section.items.map((item) => (
            <button
              key={item.key}
              type="button"
              role="menuitem"
              disabled={item.disabled}
              onClick={() => {
                item.onSelect();
                onClose();
              }}
              className={cn(
                'flex w-full items-center justify-between px-3 py-1.5 text-left text-sm text-ink hover:bg-paper focus:bg-paper focus:outline-none disabled:opacity-40',
                item.danger && 'text-alarm',
              )}
            >
              <span>{item.label}</span>
              {item.hint && <span className="font-mono text-[10px] text-ink-muted">{item.hint}</span>}
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}
