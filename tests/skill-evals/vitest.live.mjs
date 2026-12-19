export default {
  root: "../..",
  test: { include: ["skills/catalog/*/evals/*.eval.mjs"], testTimeout: 1100000, bail: 1, retry: 0 },
};
