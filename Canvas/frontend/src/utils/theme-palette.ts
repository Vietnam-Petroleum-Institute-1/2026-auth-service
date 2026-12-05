import { ChartPalette } from './chart-options';
import { Theme } from './host-bridge-protocol';

// Mirrors the CSS tokens in globals.css; ECharts draws on <canvas> so it needs literal colours.
export const CHART_PALETTES: Record<Theme, ChartPalette> = {
  paper: {
    ink: '#1b2a2f',
    muted: '#5b6b70',
    grid: '#dfe5e3',
    actual: '#0f6e6e',
    plan: '#c98a04',
    negative: '#b42318',
    series: ['#0f6e6e', '#c98a04', '#3d5a80', '#8a4f7d', '#5f7f3a', '#b45f06', '#4a6670'],
  },
  blueprint: {
    ink: '#e8f0f7',
    muted: '#a3bad0',
    grid: '#24507a',
    actual: '#4fd1c5',
    plan: '#f6c453',
    negative: '#ff8a7a',
    series: ['#4fd1c5', '#f6c453', '#9ec5fe', '#e6a6d6', '#b5e48c', '#ffb36b', '#cfd8e3'],
  },
};
