import { formatTravelMinutes } from './planner';

describe('formatTravelMinutes', () => {
  it('returns empty for missing or negative values', () => {
    expect(formatTravelMinutes(null)).toBe('');
    expect(formatTravelMinutes(0)).toBe('');
    expect(formatTravelMinutes(-30)).toBe('');
  });

  it('formats minutes, whole hours and mixed durations', () => {
    expect(formatTravelMinutes(45)).toBe('45 minute');
    expect(formatTravelMinutes(60)).toBe('1 ghanta');
    expect(formatTravelMinutes(120)).toBe('2 ghante');
    expect(formatTravelMinutes(150)).toBe('2 ghante 30 minute');
  });
});
