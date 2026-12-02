---
title: "Audio-Visual Temporal Forgery Localization without Training on Deepfakes"
subtitle: "A self-supervised method that identifies when forgery occurs in audio and video without training on generated deepfakes."
date: 2026-12-02
type: publication
tags: [CV]
thumbnail: /works/audio-visual-temporal-forgery-localization/figure-1.png
---

# Abstract

Utterance-level manipulations can alter the entire meaning of a video, creating the need to localize such forgeries at fine temporal resolution.
Existing methods for audio-visual temporal forgery localization are trained on generated deepfake videos.
This encourages reliance on generator-specific artifacts that limit generalization as generation methods evolve.
We propose, to our knowledge, the first self-supervised audio-visual temporal forgery localizer that produces ranked interval proposals while training entirely on genuine clips and controlled corruptions derived from them.
From frozen speech representations, we derive frame-level cues for audio-visual agreement, temporal alignment, and modality-specific artifacts.
We formulate localization as interval hypothesis testing, comparing each admissible interval against a clip-specific null baseline estimated from the remainder of the clip.
A conformal calibration on genuine reference clips bounds the false-alarm rate.
On AV-Deepfake1M, our deepfake-free self-supervised method outperforms the strongest weakly supervised localizer on AP at every reported IoU threshold from 0.2 through 0.7, and on mAR@20.
Although designed for localization, our approach also outperforms existing deepfake-free methods for clip-level detection on the same dataset.
Code is available at https://github.com/0Zeta/cast.

<img src="./audio-visual-temporal-forgery-localization/figure-2.png" alt="Figure 2. Overview of the temporal forgery localization method.">
