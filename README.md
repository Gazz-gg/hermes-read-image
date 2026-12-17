# read-image for Hermes Agent

One tool, `read_image`: open a local image file and put it in the running model's own vision, the way a file is read. Every other agent harness has one (Claude Code's Read, Codex, Pi). Hermes only has `vision_analyze`, which often hands the image to a second "describer" model instead.

## What it does

The tool reads the file, resizes it with Pillow only when it is too big (over 3.5 MB or 2048 px on its long edge), and returns it in Hermes's own multimodal tool-result envelope. Hermes then decides with the model that is really running, fallback included:

- **a model that can see** gets the pixels and looks at them itself, with no second model and no description;
- **a text-only model** gets a plain message: no image reached it, so it should not guess or look for the content elsewhere, and it should call `vision_analyze` for a description or say it cannot see.

The plugin contains no routing logic and uses no Hermes internals, only the public plugin API (`ctx.register_tool`). A Hermes update does not erase it.

## Proven on Hermes v1.0.5 (2026-12-17)

- Nemotron 3.5 Super VL on Kilo Code: `read_image` ran in 0.00 s, and the model described the screenshot from its own vision. The provider billed one image, and no auxiliary vision call was made.
- Solar Mini 4.5 on Nous (text-only): the model said that read_image could not show it the image, then called `vision_analyze` and answered from that description. It did not invent anything.

## Install

```
hermes plugins install Gazz-gg/hermes-read-image --enable
```

Add `-p <profile>` before `plugins` for each Hermes profile that should have the tool. It appears in the next session. Update later with `hermes plugins update read-image`.

Requires Hermes Agent 1.0 or later. Pillow is optional: without it, images over 3.5 MB are refused instead of resized.

### Develop

Clone this repository, then link the folder to `<HERMES_HOME>/plugins/read-image` (or `profiles/<name>/plugins/read-image`) and run `hermes plugins enable read-image`. Every linked profile picks up an edit in the next session.

## Why not `vision_analyze`

With an `auxiliary.vision` backend configured, `vision_analyze` describes every image through that second model, even for a model that can see. With `agent.image_input_mode: native`, a text-only model gets "Answer using built-in vision" and no image, which pushes it to guess. `read_image` leaves `vision_analyze` in place for what it does well, describing an image for a model that cannot see, and gives a model that can see its own eyes.

## License

MIT.

## Files

- `__init__.py`: the tool and its registration.
- `plugin.yaml`: the manifest.
