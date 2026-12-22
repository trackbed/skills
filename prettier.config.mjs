export default {
  endOfLine: "lf",
  plugins: [
    "@ianvs/prettier-plugin-sort-imports",
    "prettier-plugin-packagejson",
    "prettier-plugin-sh",
  ],
  proseWrap: "never",
  tabWidth: 2,
  useTabs: false,
  overrides: [
    {
      files: ["trackbed/scripts/synced-contracts.yaml"],
      options: { parser: "json" },
    },
    {
      // `variant: 3` selects the plugin's Bats grammar.
      files: ["*.bats"],
      options: { parser: "sh", variant: 3 },
    },
  ],
};
