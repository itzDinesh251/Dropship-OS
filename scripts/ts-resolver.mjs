// Node ESM resolver shim: lets extensionless relative TS imports ("./env")
// resolve to their ".ts" files when running sources directly under
// --experimental-strip-types. (Next's webpack resolves them natively, so the
// app code keeps its extensionless import style.)
export async function resolve(specifier, context, next) {
  try {
    return await next(specifier, context);
  } catch (err) {
    const relative = specifier.startsWith("./") || specifier.startsWith("../");
    const noExt = !/\.[cm]?[jt]sx?$|\.json$/i.test(specifier);
    if (err && err.code === "ERR_MODULE_NOT_FOUND" && relative && noExt) {
      return next(`${specifier}.ts`, context);
    }
    throw err;
  }
}
