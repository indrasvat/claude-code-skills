# Cold proof verifier for stills

Give a fresh reviewer the final images and their proposed comment captions.
Review at GitHub comment width, including a typical phone width, then open
each image at full size to confirm that outlines and badges leave glyphs clear.

Use this prompt:

> Read the images and captions as a PR reviewer seeing the change for the
> first time. For each image, return its filename, one verdict below, and one
> sentence naming what you see or the edit needed. Judge from the pixels and
> captions alone.
>
> - **GLANCEABLE** — one point is obvious. The caption names the build(s) and
>   the relevant result. The crop leaves enough context, and the result is
>   legible at comment width. The rounded mark points to the result and the
>   legend or caption identifies it. Marks leave glyphs clear.
> - **CROWDED** — the subject takes searching, is hard to read, competes with
>   other points, or has too little context to understand it. Name the area
>   to crop, enlarge, or split.
> - **UNMARKED** — the mark, its label, or the caption is missing or fails
>   to identify the decisive evidence. Name the result that needs a mark.

Require GLANCEABLE on every still. Fix flagged images, regenerate their
sidecars, and rerun the comment gate and the visual review.
