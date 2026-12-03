// Guard service-launching npm commands; static tests and builds remain available.
if (process.env.GITHUB_ACTIONS !== 'true' && process.env.KURS_ALLOW_LOCAL_SERVICES !== '1') {
  console.error('Local servers are disabled by workplace policy. Use isolated GitHub Actions for integration tests. Set KURS_ALLOW_LOCAL_SERVICES=1 only after an explicit local-run request.');
  process.exit(1);
}
