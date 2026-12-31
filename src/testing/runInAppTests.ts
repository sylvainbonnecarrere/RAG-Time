import { runAllInAppTests } from './inAppTestRunner';

async function main(): Promise<void> {
  const results = await runAllInAppTests();

  let failedCount = 0;
  let passedCount = 0;

  console.log('\n=== In-App Test Results ===\n');

  for (const result of results) {
    if (result.status === 'failed') {
      failedCount++;
      console.log(`[FAIL] ${result.category} | ${result.name}`);
      console.log(`   ID: ${result.id}, Duration: ${result.durationMs}ms`);
      if (result.details) {
        console.log(`   Details: ${result.details}`);
      }
      console.log('');
    } else {
      passedCount++;
      console.log(`[PASS] ${result.category} | ${result.name} (${result.durationMs}ms)`);
    }
  }

  console.log(`\n=== Summary ===`);
  console.log(`Total: ${results.length}`);
  console.log(`Passed: ${passedCount}`);
  console.log(`Failed: ${failedCount}`);

  if (failedCount > 0) {
    console.log('\nSome tests failed.');
    process.exit(1);
  } else {
    console.log('\nAll tests passed.');
    process.exit(0);
  }
}

main().catch((error) => {
  console.error('Error running tests:', error);
  process.exit(1);
});
