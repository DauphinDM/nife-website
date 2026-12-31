# Compiler limits

## Known limits

`nifec` lowers typed syntax directly to x86-64. It has no intermediate representation and no general register allocator, instead using frame slots, function-wide register placement for hot loop variables, and bounded inlining of small pure single-return functions. There is no DWARF debug information, no Windows unwind metadata, and no support for variadic native calls.

Export signatures accept only value scalars (`void`, `i32`, `i64`, `u32`, `u64`, `f32`, `f64`) and numeric-only structs passed by value. Pointers, strings, buffers, enums, non-numeric structs, callbacks, `SONAME`, export forwarders, and init or shutdown exports are not supported.

Interfaces support static dispatch through top-level `interface` declarations, required and default methods, supertraits, and `impl Interface for Type`. Dynamic trait objects, vtables, fat pointers, interface-typed values, generic interfaces, generic or blanket impls, impls for built-in types or `str`/`buffer`/interfaces, and associated items, operators, or conversions remain unsupported. Generic interfaces and generic impl headers report `E0234`.

Structs are value types with positional construction, fields, copies, methods, and numeric-only C ABI exports. Payload-free enums are nominal 4-byte scalars; payload enums carry an `i32` tag and aligned payload union. Payload enums and generic declarations are rejected at the C ABI boundary.

Generic functions, value structs, payload-free enum type arguments, methods with owner or own type parameters, generic payload enums, const generic `i32` parameters, and explicit `::<...>` arguments work. Inference is conservative and has no expected-type inference. Unsupported generic features include generic interfaces and impl headers, generic-derived exports, `void` or `buffer` type arguments, and `E0508` is retired. See [Libraries & API](../lib/README.md) for the full library surface.

Buffer ownership is affine and move-only. Internal `buffer` and `mut buffer` parameters own and drop their allocation; `drop x;` and mutable-owner reassignment release or replace owners. Non-escaping `in` and `ref` views cover buffers, concrete fixed arrays, and concrete value structs, including field and index chains. Still unsupported: buffer or string byte indexing and `str` views (`E0609`), byte slices, returned views or borrows, generic enum views (`E0606`), view fields declared in structs, lifetime annotations, garbage-collected ownership, buffer ternary or match-expression results, owned buffer or array fields, and user-defined destructors. Native `extern` buffer parameters remain `in`/`ref`, and exported C ABI signatures remain buffer-free.

Other unsupported items include guards on `else` (`E0434`), `mut`/`in`/`ref` pattern modifiers, enum C interop, struct casts, non-numeric C struct fields, dynamic trait objects, and classes. `Option` and `Result` ship as opt-in library modules in `core`; there is no implicit prelude. See [Limits & Status](../README.md#limits) for the complete list.
