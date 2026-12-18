import { ROAD_STATUS_LABELS, travelTime, verifiedAgo } from './road-api';

describe('road status labels', () => {
  it('has a label for every status including unknown', () => {
    expect(ROAD_STATUS_LABELS.open).toBe('Open');
    expect(ROAD_STATUS_LABELS.closed).toBe('Closed');
    expect(ROAD_STATUS_LABELS.unknown).toBe('No verified report');
  });
});

describe('verifiedAgo', () => {
  it('says so when there is no verified report', () => {
    expect(verifiedAgo(null)).toContain('koi verified report nahi');
    expect(verifiedAgo('not-a-date')).toContain('koi verified report nahi');
  });

  it('describes recent verification in minutes and hours', () => {
    const minutesAgo = new Date(Date.now() - 20 * 60000).toISOString();
    expect(verifiedAgo(minutesAgo)).toBe('20 minute pehle verify hua');
    const hoursAgo = new Date(Date.now() - 3 * 3600000).toISOString();
    expect(verifiedAgo(hoursAgo)).toBe('3 ghante pehle verify hua');
  });

  it('flags old news as stale', () => {
    const daysAgo = new Date(Date.now() - 4 * 86400000).toISOString();
    expect(verifiedAgo(daysAgo)).toContain('khabar purani hai');
  });
});

describe('travelTime', () => {
  it('formats minutes and hours', () => {
    expect(travelTime(null)).toBe('');
    expect(travelTime(45)).toBe('45 min');
    expect(travelTime(120)).toBe('2 hr');
    expect(travelTime(150)).toBe('2 hr 30 min');
  });
});
