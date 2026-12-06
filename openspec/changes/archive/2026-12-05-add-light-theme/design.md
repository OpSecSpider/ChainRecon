# Design

## Decisions

### 1. Two variable sets

`:root` holds the light palette; `:root[data-theme="dark"]` holds today's values unchanged. The theme is applied by setting `document.documentElement.dataset.theme` before first paint (a few lines at the top of `<body>` reading `localStorage`), so the page never flashes dark.

### 2. Colours from variables only

New variables for what is hard-coded today: `--header-bg`, `--shadow`, `--edge`, `--edge-label`, `--edge-label-halo`, `--node-text`, plus one per category (`--c-exchange`, `--c-mixer`, …). `COLORS` in the JS becomes a function `themeColors()` reading them with `getComputedStyle`; the graph, the exposure rings and the timeline call it when they draw. A selftest greps the page: no hex or `rgba(` colour outside the two variable blocks, except `transparent`/`currentColor`.

### 3. Switching redraws in place

The switch sets `data-theme`, stores it, and calls `network.setOptions` with new node/edge colours (`network.body.data.nodes.update` for per-node colours) and re-renders the open Overview ring and timeline. Positions, selection and step history are not touched.

### 4. Category colours on white

Today's neon tones (`#3fdf87`, `#ffc857`, `#3fd8e8`) are too pale on white. Light values are picked per category for ≥ 3:1 against the light background and the dark values kept as they are. The legend uses the same variables, so legend and graph always agree. Exports are unaffected: they build their colours in Python.

### 5. Header mark

`<h1>🕸️ ChainRecon</h1>` (U+1F578 U+FE0F). The page `<title>` stays text only.
