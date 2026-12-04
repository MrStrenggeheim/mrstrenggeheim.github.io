---
title: "TenSlate: A tensor network canvas"
subtitle: "A solver-independent tensor-network whiteboard for the research repository you already use."
date: 2026-12-04
type: blog
author: Florian Hunecke
tags: [Tensor Networks, VS Code, Scientific Computing, Visualization]
thumbnail: /assets/thumbnails/tenslate-banner.webp
---

How many train journeys connect two towns with exactly one change?
If three trains reach a junction and each connects to either of two onward trains, that junction contributes six journeys.
Sum over the junctions to get the total.

```{=html}
<link rel="stylesheet" href="/works/tenslate/article.css">
<figure class="ts-trains">
  <svg viewBox="0 0 640 128" role="img" aria-labelledby="ts-train-title ts-train-desc">
    <title id="ts-train-title">Two matrices joined at their shared index</title>
    <desc id="ts-train-desc">Free ends i and j mark the towns. The shared line k marks the junction.</desc>
    <g class="ts-bonds"><path d="M56 79H584"/><circle cx="221" cy="79" r="28"/><circle cx="419" cy="79" r="28"/></g>
    <g class="ts-letters"><text x="221" y="86">A</text><text x="419" y="86">B</text></g>
    <g class="ts-indices"><text x="73" y="47">Start · i</text><text x="320" y="47">Junction · k</text><text x="561" y="47">End · j</text></g>
  </svg>
  <figcaption>The circles store train counts. Their shared line denotes the sum over junctions.</figcaption>
</figure>
```

That is matrix multiplication.
`A[i,k]` counts first legs, `B[k,j]` onward legs. Their product counts journeys for each pair of towns `i,j`.
The shared index `k` disappears in the sum. This operation is called a *contraction*.

## From two train tables to a lattice of spins

The train diagram is already a [tensor network](https://en.wikipedia.org/wiki/Tensor_network).
Choose a start and an end, then sum over the junction to get one entry of the result.
Now imagine a table with 40 indices, one for each spin in a sheet of magnetic material.
Each index can be up or down, giving 2⁴⁰ possible patterns.
A pure quantum state assigns each pattern an *amplitude*, a number whose squared magnitude gives the probability of observing that pattern when measuring the spins along the chosen axis.

How could we describe that state without storing a trillion numbers?
In the lattice construction [Verstraete and Cirac proposed](https://arxiv.org/abs/cond-mat/0407066), each spin gets its own small array, or *tensor*.
One leg selects up or down. The other legs connect neighboring tensors through shared indices called *virtual bonds*.
To find the amplitude of one pattern, fix every spin leg to its chosen value, multiply the local entries, and sum over the virtual bonds just as we summed over junctions.
The same tensors supply every pattern. If only a few values per bond suffice to describe the state accurately, that reuse saves memory.

A researcher might want the *ground state*, the state with the lowest energy for a given set of interactions.
A numerical *solver* can search for it by adjusting the tensor entries and contracting the network to estimate the energy after each update.
The order of contraction matters because some orders create much larger intermediate arrays than others.

TenSlate is a solver-independent canvas for planning that calculation in VS Code.
Researchers can sketch a contraction order on the same board whether their solver runs in Python, in Julia, or is still being designed.

## Build a square-lattice PEPS

The lattice construction above is a *projected entangled pair state* (PEPS).
For large lattices, contracting the network exactly can be prohibitively expensive. [Lubasch, Cirac and Bañuls](https://arxiv.org/abs/1311.6696) compared ways to approximate that contraction when optimizing states and evaluating observables.
On a three-by-three lattice, we can inspect one such sum directly.

```{=html}
<div class="ts-build">
  <figure class="ts-figure">
    <img class="ts-light" src="/works/tenslate/build-add-light.webp" alt="PEPS lattice in the Insert picker.">
    <img class="ts-dark" src="/works/tenslate/build-add-dark.webp" alt="PEPS lattice in the Insert picker.">
    <figcaption><b>Insert the network.</b> Choose <b>Insert → Examples → PEPS lattice</b>. To place individual tensors instead, choose <b>Components → Tensor</b>.</figcaption>
  </figure>
  <figure class="ts-figure">
    <img class="ts-light" src="/works/tenslate/build-edit-light.webp" alt="Editing bond k between A11 and A12.">
    <img class="ts-dark" src="/works/tenslate/build-edit-dark.webp" alt="Editing bond k between A11 and A12.">
    <figcaption><b>Edit an index.</b> Double-click the dimension on bond <code>k</code> between <code>A11</code> and <code>A12</code>. Enter confirms an edit. Here the dimension is four.</figcaption>
  </figure>
</div>
```

### Contract the top-left pair

Select `A11`, Shift-click `A12`, then choose **Contract**.
How many legs cross the boundary around those two sites?

```{=html}
<figure class="ts-figure ts-board">
  <div class="ts-controls" hidden>
    <fieldset><legend>Board step</legend>
      <label><input type="radio" name="ts-step" value="editor" checked><span class="pill">Lattice</span></label>
      <label><input type="radio" name="ts-step" value="select"><span class="pill">Select pair</span></label>
      <label><input type="radio" name="ts-step" value="contract"><span class="pill">Contract</span></label>
    </fieldset>
  </div>
  <img src="/works/tenslate/editor-dark.webp" width="4120" height="2192" alt="The TenSlate editor with a nine-site lattice and a contraction note.">
  <figcaption aria-live="polite">Nine sites form a square lattice. Each site has a short diagonal leg of its own.</figcaption>
  <noscript><p>View the <a href="/works/tenslate/select-light.webp">selected pair</a> and the <a href="/works/tenslate/contract-light.webp">contracted board</a>.</p></noscript>
</figure>
<script defer src="/works/tenslate/editor-steps.js"></script>
```

**Five legs survive.** Two physical indices and three virtual bonds give 2² × 4³ = 256 entries.
Each entry sums four products.
`A11` and `A12` have 32 and 128 entries respectively.
Their intermediate tensor is larger than both inputs combined.

## What goes in the repository

A `*.board.json` file can link a tensor to its optimizer using a repository-relative path. Run the existing benchmark and import its CSV or JSON output beside the proposal.

The [lattice board](/works/tenslate/lattice.board.json) begins with these fields, shown here as YAML.

```yaml
schemaVersion: 1
grid: 24
tensorShape: round
nodes:
  - id: n-c83898da-9e89-4ac2-9a9c-831f98c0daea
    kind: tensor
    label: A11
    x: 2
    y: 2
```

Coordinates place `A11` on the grid. Shared index IDs preserve its bond to `A12` when either tensor moves.
The [board format](https://github.com/MrStrenggeheim/tenslate/blob/418c16be4e04a8fa05bcd6450da55b693ced618f/docs/board-format.md) also records ordered output indices, including shared indices retained in batched matrix multiplication.

## One contraction engine for the editor and the agent

Ask a coding agent to contract the selected pair.
Through the Model Context Protocol (MCP), it reads the selection and submits the tensor IDs with the board revision.
If a collaborator edits first, the revision check tells the agent to reread the board.

The **Contract** button and MCP call use the same [symbolic contraction engine](https://github.com/MrStrenggeheim/tenslate/blob/418c16be4e04a8fa05bcd6450da55b693ced618f/model.js).
It keeps any index used outside the selection or named in `output`, and sums the remaining internal indices by default.
Validated operations become one document edit.
Computing the 256 numerical entries remains the solver’s job.

## How a board becomes a figure

The editor and SVG exporter share [drawing conventions](https://github.com/MrStrenggeheim/tenslate/blob/418c16be4e04a8fa05bcd6450da55b693ced618f/docs/diagram-conventions.md) for tensor outlines, attachment points and wire routing.
Crossing lines pass independently.
Three axes sharing one index meet at a marked junction.
Export preserves custom outlines and pinned attachments.

Both paper figures below were redrawn through MCP and exported as transparent SVGs.

### Which tensors matter at a boundary?

In [Barthel’s first figure](https://arxiv.org/pdf/2611.37950#page=2), shading identifies tensors that can drop out of an entanglement measurement on a 48-site ring.
The surviving tensors trace the influence of the boundary through successive scales.

```{=html}
<figure class="ts-figure ts-paper">
  <img loading="lazy" src="/works/tenslate/mera-layers.svg" alt="Sixteen physical indices across the top of three layers of rectangular U tensors and downward-pointing W triangles.">
  <figcaption>Sixteen sites around the 47/0 boundary. Read upward from the two bottom states. Dots mark the boundary’s causal cone. Side bonds continue around the ring.</figcaption>
</figure>
<p><a href="/works/tenslate/mera-layers.svg" download>Download the SVG</a> · <a href="/works/tenslate/mera-layers.board.json" download>Download the editable board</a></p>
```

### How can identical trees use different amounts of memory?

In [Lindoy and Rungger’s first figure](https://arxiv.org/pdf/2611.28181#page=2), each electronic configuration has its own tree of tensors describing its vibrational environment.
The branches follow the same pattern, but each tree can adapt its bond dimensions independently.
Their figure encodes that difference in the line widths.

```{=html}
<figure class="ts-figure ts-paper">
  <img loading="lazy" src="/works/tenslate/multiset-trees.svg" alt="Two trees stacked vertically. Each root has three children. The outer children branch again, while the middle child ends in a single open leg.">
  <figcaption>Follow the left branch from each root. Its dimension is four above and two below. These illustrative numbers stand in for the paper’s line widths.</figcaption>
</figure>
<p><a href="/works/tenslate/multiset-trees.svg" download>Download the SVG</a> · <a href="/works/tenslate/multiset-trees.board.json" download>Download the editable board</a></p>
```

Open either board in [TenSlate for VS Code](https://marketplace.visualstudio.com/items?itemName=FlorianHunecke.tenslate) to edit the network.
