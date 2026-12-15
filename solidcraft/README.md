# SolidCraft plugin

- `hand-bend-relief/` is the plugin itself. Zip this folder up and that's what you install.
- `src/` is the Rust code it's built from.

## Build it

You need Rust and `wasm-tools`:

```sh
rustup target add wasm32-unknown-unknown
cargo install wasm-tools
```

Then:

```sh
cd src
cargo test
cargo build --release --target wasm32-unknown-unknown
wasm-tools component new target/wasm32-unknown-unknown/release/hand_bend_relief.wasm -o ../hand-bend-relief/hand-bend-relief.wasm
cd ..
zip -r HandBendRelief_SolidCraft.zip hand-bend-relief
```

`src/wit/plugin.wit` is the plugin interface from SolidCraft 0.44, so it loads on 0.44 and newer.

The slot maths in `src/src/pattern.rs` matches `fusion/HandBendRelief/lib/bend_math.py`. If you
change one, change the other.
