import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'

// Inline rule: marks JSX element names as variable references so that
// no-unused-vars does not false-positive on components used only in JSX.
// Mirrors eslint-plugin-react/jsx-uses-vars without requiring the package.
// Lowercase names (<div>) are HTML tags, not variables, so they are skipped.
// The rule emits no violations — it only marks usage.
const jsxUsesVarsPlugin = {
  rules: {
    'jsx-uses-vars': {
      meta: { type: 'problem' },
      create(context) {
        const sourceCode = context.sourceCode;
        return {
          JSXOpeningElement(node) {
            if (node.name.type === 'JSXIdentifier') {
              if (/^[a-z]/.test(node.name.name)) return;
              sourceCode.markVariableAsUsed(node.name.name, node.name);
            } else if (node.name.type === 'JSXMemberExpression') {
              let root = node.name;
              while (root.type === 'JSXMemberExpression') root = root.object;
              if (root.type === 'JSXIdentifier') {
                sourceCode.markVariableAsUsed(root.name, root);
              }
            }
          },
        };
      },
    },
  },
};

export default [
  { ignores: ['dist'] },
  js.configs.recommended,
  {
    files: ['src/**/*.{js,jsx}'],
    plugins: {
      'react-hooks': reactHooks,
      local: jsxUsesVarsPlugin,
    },
    languageOptions: {
      globals: globals.browser,
      parserOptions: {
        ecmaFeatures: { jsx: true },
      },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'local/jsx-uses-vars': 'warn',
    },
  },
]
