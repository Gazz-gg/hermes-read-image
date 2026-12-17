# read-image for Hermes Agent

One image tool. The plugin replaces Hermes's built-in `vision_analyze` under the same name. **A model that can see looks at the image with its own eyes, and no other model is called.** A text-only model is told it cannot see, and gets a written description only when it asks for one. There is one tool, and the model has no choice to get wrong.

## Why

Every other agent harness reads an image directly (Claude Code's Read, Codex, Pi). In Hermes, `vision_analyze` depends on configuration:

- with an `auxiliary.vision` backend set, every image is described by that second model, even for a model that can see;
- with `agent.image_input_mode: native`, a text-only model gets "Answer using built-in vision" and no image, which pushes it to guess.

A second tool next to `vision_analyze` does not solve this: both promise "you will see the image", and models pick the built-in one.

## What it does

For a local image file, the tool reads the file, crops it if `region` is given, and resizes it with Pillow only when it is over 3.5 MB or 2048 px on its long edge. It returns the image in Hermes's own multimodal tool-result envelope. **No other model is called.**

Hermes then decides with the model that is really running, fallback included:

- **a model that can see** gets the pixels and answers from them;
- **a text-only model** gets this message instead: "No image reached you: this model cannot see images. Call vision_analyze again with the same image_url and ask_vision_model set to true". That second call, and only that one, sends the image to your `auxiliary.vision` model, and its description comes back.

`ask_vision_model` is the only new argument. Its description says to set it only after being told that no image arrived.

Web URLs and `data:` URLs go to the built-in tool unchanged.

Checked on Hermes v1.0.5 with a question that names no tool. Nemotron 3.5 Super VL and Nemotron 3 Nano Omni each made one call, never set `ask_vision_model`, and triggered no auxiliary vision call. Solar Mini 4.5 (text-only) made the plain call, then a second one with `ask_vision_model: true`, and said that the description came from a vision model.

## Requirements

- Hermes Agent 1.0 or later.
- `agent.image_input_mode: auto` (the default) and an `auxiliary.vision` model, used only when a text-only model asks for a description.
- The `tools.override` capability granted to this plugin, since replacing a built-in tool needs your consent. Without it, Hermes refuses the override and the built-in `vision_analyze` stays.
- Pillow is optional: without it, images over 3.5 MB are refused instead of resized.

## Install

```
hermes plugins install Gazz-gg/hermes-read-image --enable
```

Then grant `tools.override` to `read-image` when Hermes asks. If it does not ask, set `plugins.entries.read-image.allow_tool_override: true` in the profile's `config.yaml`. Check with `hermes plugins capabilities read-image`. Repeat with `-p <profile>` for each Hermes profile. The tool takes effect in the next session.

Update later with `hermes plugins update read-image`.

## License

MIT.
