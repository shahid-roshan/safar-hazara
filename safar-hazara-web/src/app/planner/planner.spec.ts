import { formatTravelMinutes } from './planner';

describe('formatTravelMinutes', () => {
  it('returns empty for missing or negative values', () => {
    expect(formatTravelMinutes(null)).toBe('');
    expect(formatTravelMinutes(0)).toBe('');
    expect(formatTravelMinutes(-30)).toBe('');
  });

  it('formats minutes, whole hours and mixed durations', () => {
    expect(formatTravelMinutes(45)).toBe('45 minutes');
    expect(formatTravelMinutes(60)).toBe('1 hour');
    expect(formatTravelMinutes(120)).toBe('2 hours');
    expect(formatTravelMinutes(150)).toBe('2 hours 30 minutes');
  });
});
