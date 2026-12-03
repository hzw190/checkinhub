const userAgent = process.env.npm_config_user_agent || '';
if (!/^pnpm\/10\.(?:2[0-9]|[3-9][0-9]|[1-9][0-9]{2,})\.\d+(?:\s|$)/.test(userAgent)) {
  process.stderr.write('Use pnpm 10.20.0 or a newer pnpm 10.x release.\n');
  process.exitCode = 1;
}
