
## Addendum: TypeScript version for the generator
packages/shared-types pins TypeScript 5.x. openapi-typescript builds its output with the TypeScript compiler API, which TypeScript 7 does not provide, so the generator crashes under it. Revisit when openapi-typescript supports TypeScript 7.
