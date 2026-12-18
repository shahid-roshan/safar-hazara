import { apiUrlForHostname } from './config';

describe('apiUrlForHostname', () => {
  it('uses the local backend on localhost', () => {
    expect(apiUrlForHostname('localhost')).toBe('http://localhost:8000');
    expect(apiUrlForHostname('127.0.0.1')).toBe('http://localhost:8000');
  });

  it('uses the live backend everywhere else', () => {
    expect(apiUrlForHostname('safar-hazara.netlify.app')).toBe(
      'https://safar-hazara.vercel.app',
    );
    expect(apiUrlForHostname('')).toBe('https://safar-hazara.vercel.app');
  });
});
