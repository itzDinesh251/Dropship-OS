// Registers the extensionless→.ts resolver hook (see ts-resolver.mjs).
// Usage: node --experimental-strip-types --import ./scripts/register-ts.mjs scripts/selftest.mjs
import { register } from "node:module";

register("./ts-resolver.mjs", import.meta.url);
