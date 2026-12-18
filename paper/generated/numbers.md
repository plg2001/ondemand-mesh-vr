# Where every number of the paper comes from

Made by `py -3 paper/scripts/check_numbers.py`; sources are under `benchmarks/results/`. «Recomputed» is the raw value before rounding.

| In the paper | What | Written | Recomputed | Source | |
|---|---|---|---|---|---|
| discussion | cost model: room, 12 objects at once, s | 24.9 | 24.9 | `analisi_passaggi_20261211/exp6.json (simulation of 11 December)` | ok |
| discussion | cost model: median wait, one every 2 s, s | 9.6 | 9.6 | `analisi_passaggi_20261211/exp6.json (simulation of 11 December)` | ok |
| discussion | the first engine (scene_ready_s) | 27.8 | 27.799 | `passaggi_scena_passaggi_insieme_20261211_133222` | ok |
| discussion | the first engine (median_latency_s) | 13.4 | 13.358 | `passaggi_scena_passaggi_ogni2_20261212_104828` | ok |
| filling and showing | preparing the 12 sketches, s (with the server's start) | 26 | 25.68 | `paper_edge_20261214/rows*.json, health` | ok |
| filling and showing | the first server's encoding, 12 objects, s | 26 | 26.07 | `paper_edge_20261214/before.json` | ok |
| filling and showing | meshes identical to the first server's, byte by byte (eleven) | 11 | 11 | `passaggi_scena_oggi_insieme_20261211_132826 and passaggi_scena_finale_insieme_20261212_160506` | ok |
| introduction | shortest mesh, tokens (bytes) | 43 | 43 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| introduction | longest mesh, tokens (bytes) | 885 | 885 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| introduction | a pass with 8 objects against one | 1.9 | 1.89 | `analisi_passaggi_20261211/exp2b.json` | ok |
| where the time goes | decoding's share of the server's time, least (box excluded), % | 57 | 57.1 | `edge_stadi_20261210/edge_requests_meshinpainting.csv` | ok |
| where the time goes | the same, most, % | 85 | 84.82 | `edge_stadi_20261210/edge_requests_meshinpainting.csv` | ok |
| where the time goes | encoder on the PC, shortest, s | 2.1 | 2.106 | `edge_stadi_20261210/edge_requests_meshinpainting.csv` | ok |
| where the time goes | encoder on the PC, longest, s | 3.6 | 3.599 | `edge_stadi_20261210/edge_requests_meshinpainting.csv` | ok |
| equation 1 | fixed part of a pass, ms | 27.3 | 27.332 | `analisi_passaggi_20261211/exp2b.json (least squares)` | ok |
| equation 1 | each object more, ms | 3.6 | 3.637 | `analisi_passaggi_20261211/exp2b.json (least squares)` | ok |
| where the time goes | per object, one in the pass, ms | 29.9 | 29.93 | `analisi_passaggi_20261211/exp2b.json (least squares)` | ok |
| where the time goes | per object, eight in the pass, ms | 7.1 | 7.071 | `analisi_passaggi_20261211/exp2b.json (least squares)` | ok |
| where the time goes | desktop CPU, 8 objects against one | 1.4 | 1.44 | `analisi_passaggi_20261211/exp5.json` | ok |
| where the time goes | MeshPad, a pass with one object, ms | 61 | 60.78 | `meshpad_batch_20261125_161108/results.json` | ok |
| where the time goes | MeshPad, a pass with six, ms | 63 | 62.53 | `meshpad_batch_20261125_161108/results.json` | ok |
| where the time goes | Quest 2 GPU, one pass, ms | 684 | 684.1 | `quest/20261204_170827_device` | ok |
| where the time goes | Quest 2 CPU, one pass, ms | 110 | 109.95 | `quest/20261204_152416_device` | ok |
| where the time goes | headset CPU against the Edge's replayed pass | 3.7 | 3.674 | `as above` | ok |
| where the time goes | the first server's use of the bandwidth (a tenth) | 0.1 | 0.099 | `edge_stadi_20261210/edge_requests_meshinpainting.csv` | ok |
| where the time goes | encoder on the headset, shortest, s | 8.5 | 8.48 | `quest/20261204_152416_device/ondevice_load.csv` | ok |
| where the time goes | encoder on the headset, longest, s | 10.3 | 10.32 | `quest/20261204_152416_device/ondevice_load.csv` | ok |
| where the time goes | encoder's memory, GB | 1.3 | 1.267 | `checkpoints/ondevice/meshinpainting/encoder.safetensors` | ok |
| table 1 | sketch, smallest, KB | 0.5 | 0.495 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| table 1 | sketch, largest, KB | 1.6 | 1.624 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| table 1 | encoder output, KB | 306 | 305.66 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| table 1 | cache after the prompt, 16 bits, MB | 4.7 | 4.654 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| table 1 | cache per token, 16 bits, KB | 23 | 23.04 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| table 1 | finished mesh, smallest, KB | 1.9 | 1.936 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| table 1 | finished mesh, largest, KB | 16.4 | 16.396 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| fill | cache per position, 32 bits, KB | 46 | 46.08 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| fill | a long row, MB | 94 | 94.37 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| fill | a short row, MB | 59 | 58.98 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| fill | a prepared start, MB | 9.5 | 9.539 | `spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition` | ok |
| fill | pass launched one operation at a time, ms | 56 | 56.38 | `analisi_passaggi_20261211/exp2.json` | ok |
| fill | a pass of the server we started from, ms | 72 | 72.46 | `edge_stadi_20261210/edge_requests_meshinpainting.csv` | ok |
| fill | the same pass replayed, longest cache, ms | 36 | 36.03 | `analisi_passaggi_20261211/exp2.json` | ok |
| fill | the same pass replayed, cache of 1024, ms | 30 | 29.93 | `analisi_passaggi_20261211/exp2b.json` | ok |
| same tokens | a replayed pass with 16 bits, ms | 42 | 42.06 | `analisi_passaggi_20261211/exp2.json` | ok |
| fill | joining with a prepared start, ms | 5 | 4.55 | `paper_edge_20261214/rows8.json` | ok |
| fill | joining without it (the text says 250 ms) | 250 | 157 (prompt) + first step | `passaggi_scena_passaggi_ogni2_20261212_104828/results.json` | ok |
| figure 1 | first piece in the editor, the eight objects that found a place at once, median, s | 0.6 | 0.6 | `paper_app_20261214/objects.csv` | ok |
| figure 1 | pictures taken this much after the second written on them, at most, s | 0.0 | 0 | `paper_app_20261214/times.txt` | ok |
| fill | vertices per second with eight places | 140 | 140 | `analisi_passaggi_20261211/exp2b.json (least squares)` | ok |
| fill | vertices per second with any number of places (equation 1) | 275 | 274.93 | `analisi_passaggi_20261211/exp2b.json (least squares)` | ok |
| show | F-score with half of the tokens, % of the final one, median object | 72 | 71.82 | `analisi_passaggi_20261211/exp3/progressive.json` | ok |
| show | the same with 60% of the tokens | 91 | 90.84 | `analisi_passaggi_20261211/exp3/progressive.json` | ok |
| show | a line of the stream, bytes (about 20) | 20 | 20 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| show | the finished mesh against the growing one, 11 objects: largest shift, % of the size | 2 | 2 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| show | the same, the laptop, % | 29 | 29.38 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| move | decoder and speculator on storage, MB | 343 | 343.21 | `checkpoints/ondevice/meshinpainting` | ok |
| move | the same in memory, MB | 685 | 685.35 | `ondevice_load.csv (653.6 MiB)` | ok |
| equation 2 | back to work with no tokens, s | 1.8 | 1.791 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| equation 2 | per token received, ms | 10 | 10.22 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| losing the Edge | back to work with 42 tokens, s | 2.5 | 2.494 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| losing the Edge | back to work with 775 tokens, s | 9.7 | 9.712 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| move | generating a token on the headset, ms (about 40) | 41 | 40.97 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| losing the Edge | chair: tokens of the headset | 98 | 98 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| move | loading the reserve in the background, s | 3 | 3.09 | `quest/20261214_110459_wifi/ondevice_load.csv` | ok |
| move | the headset's free memory with the reserve, at least, GB | 1.8 | 1.849 | `quest/20261214_162646_wifi, 20261214_110459_wifi, 20261214_161942_wifi (fps.csv)` | ok |
| losing the Edge | frames/s while the headset generates, median | 72 | 72 | `quest/20261214_110459_wifi/reserve_events.csv` | ok |
| table 2 | 16-bit decoder on the Edge, same tokens | 11 | 11 | `paper_edge_20261214/before.json (it does not count the first token)` | ok |
| table 2 | encoder output with 8 bits | 11 | 11 | `analisi_passaggi_20261211/exp3/condquant.json` | ok |
| table 2 | weights with 8 bits | 6 | 6 | `analisi_passaggi_20261211/exp9.json` | ok |
| table 2 | weights with 4 bits | 2 | 2 | `analisi_passaggi_20261211/exp9.json` | ok |
| table 5 | edge_ucciso_dopo_5s: back to work, median, s | 1.9 | 1.914 | `riserva_scena_20261213/edge_ucciso_dopo_5s/reserve_events.csv` | ok |
| table 5 | edge_ucciso_dopo_5s: finished by the headset | 8 | 8 | `riserva_scena_20261213/edge_ucciso_dopo_5s/reserve_events.csv` | ok |
| table 5 | edge_ucciso_dopo_5s: made by the headset | 2 | 2 | `riserva_scena_20261213/edge_ucciso_dopo_5s/reserve_events.csv` | ok |
| table 5 | edge_ucciso_dopo_2s: back to work, median, s | 0.9 | 0.858 | `riserva_scena_20261213/edge_ucciso_dopo_2s/reserve_events.csv` | ok |
| table 5 | edge_ucciso_dopo_2s: finished by the headset | 8 | 8 | `riserva_scena_20261213/edge_ucciso_dopo_2s/reserve_events.csv` | ok |
| table 5 | edge_ucciso_dopo_2s: made by the headset | 4 | 4 | `riserva_scena_20261213/edge_ucciso_dopo_2s/reserve_events.csv` | ok |
| table 5 | edge_muto_dopo_5s: back to work, median, s | 1.8 | 1.766 | `riserva_scena_20261213/edge_muto_dopo_5s/reserve_events.csv` | ok |
| table 5 | edge_muto_dopo_5s: finished by the headset | 8 | 8 | `riserva_scena_20261213/edge_muto_dopo_5s/reserve_events.csv` | ok |
| table 5 | edge_muto_dopo_5s: made by the headset | 3 | 3 | `riserva_scena_20261213/edge_muto_dopo_5s/reserve_events.csv` | ok |
| table 5 | edge_riacceso: back to work, median, s | 2.3 | 2.288 | `riserva_scena_20261213/edge_riacceso/reserve_events.csv` | ok |
| table 5 | edge_riacceso: finished by the headset | 7 | 7 | `riserva_scena_20261213/edge_riacceso/reserve_events.csv` | ok |
| table 5 | edge_riacceso: made by the headset | 0 | 0 | `riserva_scena_20261213/edge_riacceso/reserve_events.csv` | ok |
| losing the Edge | the Edge's tokens in 5 s, in seconds of the reserve's work (more than a minute) | > 60 | 73 | `riserva_scena_20261213/edge_ucciso_dopo_5s/reserve_events.csv` | ok |
| table 4 | 20261203_162048_wifi: whole room, s | 205.9 | 205.852 | `quest/20261203_162048_wifi/ondemand_events.csv` | ok |
| table 4 | 20261203_162048_wifi: complete mesh, median, s | 31.8 | 31.8 | `quest/20261203_162048_wifi/ondemand_events.csv` | ok |
| table 4 | 20261203_162048_wifi: complete mesh, longest, s | 57.3 | 57.314 | `quest/20261203_162048_wifi/ondemand_events.csv` | ok |
| table 4 | 20261203_162048_wifi: lowest frames/s | 61 | 61 | `quest/20261203_162048_wifi/fps.csv` | ok |
| table 4 | 20261203_162048_wifi: median frames/s | 72 | 72 | `quest/20261203_162048_wifi/fps.csv` | ok |
| table 4 | 20261213_153943_wifi: whole room, s | 41.1 | 41.057 | `quest/20261213_153943_wifi/ondemand_events.csv` | ok |
| table 4 | 20261213_153943_wifi: complete mesh, median, s | 10.3 | 10.25 | `quest/20261213_153943_wifi/ondemand_events.csv` | ok |
| table 4 | 20261213_153943_wifi: complete mesh, longest, s | 19.1 | 19.075 | `quest/20261213_153943_wifi/ondemand_events.csv` | ok |
| table 4 | 20261213_153943_wifi: lowest frames/s | 52 | 52 | `quest/20261213_153943_wifi/fps.csv` | ok |
| table 4 | 20261213_153943_wifi: median frames/s | 72 | 72 | `quest/20261213_153943_wifi/fps.csv` | ok |
| table 4 | 20261214_162646_wifi: whole room, s | 34.0 | 33.992 | `quest/20261214_162646_wifi/ondemand_events.csv` | ok |
| table 4 | 20261214_162646_wifi: complete mesh, median, s | 9.4 | 9.35 | `quest/20261214_162646_wifi/ondemand_events.csv` | ok |
| table 4 | 20261214_162646_wifi: complete mesh, longest, s | 16.3 | 16.266 | `quest/20261214_162646_wifi/ondemand_events.csv` | ok |
| table 4 | 20261214_162646_wifi: lowest frames/s | 34 | 34 | `quest/20261214_162646_wifi/fps.csv` | ok |
| table 4 | 20261214_162646_wifi: median frames/s | 72 | 72 | `quest/20261214_162646_wifi/fps.csv` | ok |
| table 4 | 20261213_153943_wifi: first piece, median, s | 0.13 | 0.1279 | `quest/20261213_153943_wifi/ondemand_events.csv` | ok |
| table 4 | 20261213_153943_wifi: first piece, longest, s | 0.22 | 0.2218 | `quest/20261213_153943_wifi/ondemand_events.csv` | ok |
| table 4 | 20261213_153943_wifi: objects together | 6 | 6 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| table 4 | 20261214_162646_wifi: first piece, median, s | 0.12 | 0.1245 | `quest/20261214_162646_wifi/ondemand_events.csv` | ok |
| table 4 | 20261214_162646_wifi: first piece, longest, s | 0.26 | 0.2647 | `quest/20261214_162646_wifi/ondemand_events.csv` | ok |
| table 4 | 20261214_162646_wifi: objects together | 7 | 7 | `quest/20261214_162646_wifi/edge_requests.csv` | ok |
| discussion | before: objects complete within 10 s of entering the view (all but the box were beyond) | box_01 | box_01 5.9 s, roundtable_01 15.0 s, chair_01 25.9 s | `quest/20261203_162048_wifi/ondemand_events.csv` | ok |
| on the headset | a round trip on the Wi-Fi, ms (about 60) | 60 | 60 | `the two sessions' ondemand_events.csv` | ok |
| another Edge | 20261216_101344_wifi: headset and Edge | Quest 3S | Quest 3S, NVIDIA GeForce GTX 1080 Ti | `quest/20261216_101344_wifi/session.json` | ok |
| another Edge | 20261216_102209_wifi: headset and Edge | Quest 3S | Quest 3S, NVIDIA GeForce GTX 1080 Ti | `quest/20261216_102209_wifi/session.json` | ok |
| another Edge | 20261216_104128_usb: headset and Edge | Quest 2 | Quest 2, NVIDIA GeForce GTX 1080 Ti | `quest/20261216_104128_usb/session.json` | ok |
| another Edge | a pass with up to six objects, ms (median over the objects) | 15 | 15.16 | `quest/20261216_101344_wifi/edge_requests.csv` | ok |
| another Edge | objects together, at most | 6 | 6 | `quest/20261216_101344_wifi/edge_requests.csv` | ok |
| another Edge | bandwidth against the GT 1030 (ten times) | 10 | 10.08 | `spec sheets` | ok |
| another Edge | pass against the replayed GT 1030 (twice the speed) | 2 | 1.97 | `quest/20261216_101344_wifi/edge_requests.csv` | ok |
| another Edge | reading the weights at full bandwidth, ms | 1.4 | 1.416 | `ondevice_load.csv, spec sheet` | ok |
| another Edge | Quest 3S: complete mesh, median, s | 3.4 | 3.354 | `quest/20261216_101344_wifi/ondemand_events.csv` | ok |
| another Edge | Quest 3S: complete mesh, longest, s | 6.0 | 6.018 | `quest/20261216_101344_wifi/ondemand_events.csv` | ok |
| another Edge | Quest 3S: first piece, median, s | 0.23 | 0.2285 | `quest/20261216_101344_wifi/ondemand_events.csv` | ok |
| another Edge | Quest 3S: first piece, longest, s | 0.31 | 0.3063 | `quest/20261216_101344_wifi/ondemand_events.csv` | ok |
| another Edge | Quest 3S with the Edge: median frames/s | 72 | 72 | `quest/20261216_101344_wifi/fps.csv` | ok |
| another Edge | Quest 3S with the Edge: lowest frames/s, one second | 28 | 28 | `quest/20261216_101344_wifi/fps.csv` | ok |
| another Edge | Quest 3S with the Edge: seconds at the lowest | 1 | 1 | `quest/20261216_101344_wifi/fps.csv` | ok |
| another Edge | 20261216_102209_wifi: a pass on the headset's CPU, median, ms | 111 | 111.15 | `quest/20261216_102209_wifi/ondevice_timings.csv` | ok |
| another Edge | 20261216_102209_wifi: the same in frames at 72 Hz | 8 | 8 | `quest/20261216_102209_wifi/ondevice_timings.csv` | ok |
| another Edge | 20261216_102209_wifi: objects | 12 | 12 | `quest/20261216_102209_wifi/ondevice_timings.csv` | ok |
| another Edge | 20261216_104128_usb: a pass on the headset's CPU, median, ms | 125 | 125.2 | `quest/20261216_104128_usb/ondevice_timings.csv` | ok |
| another Edge | 20261216_104128_usb: the same in frames at 72 Hz | 9 | 9.01 | `quest/20261216_104128_usb/ondevice_timings.csv` | ok |
| another Edge | 20261216_104128_usb: objects | 12 | 12 | `quest/20261216_104128_usb/ondevice_timings.csv` | ok |
| another Edge | Quest 3S, split: median frames/s | 72 | 72 | `quest/20261216_102209_wifi/fps.csv` | ok |
| another Edge | Quest 3S: free memory, at least, GB | 3.0 | 3.019 | `quest/20261216_102209_wifi/fps.csv` | ok |
| another Edge | meshes equal to the reference, triangle by triangle | 36 | 36 | `the three sessions' meshes/` | ok |
| headset alone | frames/s on the headset's CPU, before | 19 | 19 | `quest/20261204_152416_device (fps.csv, ondevice_timings.csv)` | ok |
| headset alone | frames/s, after | 72 | 72 | `quest/20261214_124446_device (fps.csv, ondevice_timings.csv)` | ok |
| headset alone | seconds of generation, 12 objects | 336 | 335.57 | `quest/20261214_124446_device (fps.csv, ondevice_timings.csv)` | ok |
| headset alone | median pass, ms | 125 | 125.3 | `quest/20261214_124446_device (fps.csv, ondevice_timings.csv)` | ok |
| headset alone | longest median pass with the level left to the system, ms | 166 | 166 | `quest/20261214_115623_device (fps.csv, ondevice_timings.csv)` | ok |
| headset alone | ready after, s | 130 | 130.11 | `quest/20261214_124446_device/summary.json` | ok |
| headset alone | last mesh, s | 466 | 465.62 | `quest/20261214_124446_device/ondemand_events.csv` | ok |
| table 6 | headset alone, first piece, median, s | 299 | 299.14 | `quest/20261214_124446_device/ondemand_events.csv` | ok |
| fixed split | ready after, s | 6 | 5.62 | `quest/20261214_161942_wifi/summary.json` | ok |
| fixed split | frames/s while the headset generates | 72 | 72 | `quest/20261214_161942_wifi (fps.csv, ondevice_timings.csv)` | ok |
| fixed split | objects generated (the bench was never in view) | 11 | 11 | `quest/20261214_161942_wifi (fps.csv, ondevice_timings.csv)` | ok |
| fixed split | seconds of generation, 11 objects | 301 | 300.68 | `quest/20261214_161942_wifi (fps.csv, ondevice_timings.csv)` | ok |
| fixed split | the same 11 with the headset alone, s | 306 | 306.38 | `quest/20261214_124446_device (fps.csv, ondevice_timings.csv)` | ok |
| where the time goes | the encoder's output over the Wi-Fi, median, s | 0.04 | 0.035 | `quest/20261214_161942_wifi/ondevice_load.csv` | ok |
| table 6 | fixed split, first piece, median, s (to the nearest five) | 175 | 175 | `20261214_161942_wifi and 20261214_124446_device` | ok |
| table 6 | fixed split, room, s (to the nearest five) | 335 | 335 | `20261214_161942_wifi and 20261214_124446_device` | ok |
| what the Edge is worth | the headset alone against our system, times | 18 | 18.26 | `quest/20261214_124446_device and paper_edge_20261214` | ok |
| what the Edge is worth | the same without the preparation of either, times | 13 | 13.16 | `quest/20261214_124446_device and paper_edge_20261214` | ok |
| what the Edge is worth | the same with the preparation of both (nine), times | 9 | 9.1 | `quest/20261214_124446_device and paper_edge_20261214` | ok |
| table 6 | gain of the Edge, one at a time | 2.2 | 2.188 | `quest/20261214_124446_device and paper_edge_20261214` | ok |
| table 6 | gain of the fixed split | 1.4 | 1.39 | `20261214_161942_wifi and 20261214_124446_device` | ok |
| limitations | passes of the Quest 3S against the Quest 2's, % shorter | 11 | 11.22 | `quest/20261216_102209_wifi and 20261216_104128_usb` | ok |
| same tokens | 20261214_110459_wifi: meshes equal to the Edge's, triangle by triangle | 6 | 6 of 6 | `quest/20261214_110459_wifi/meshes against quest/20261214_162646_wifi/meshes` | ok |
| same tokens | 20261214_124446_device: meshes equal to the Edge's, triangle by triangle | 12 | 12 of 12 | `quest/20261214_124446_device/meshes against quest/20261214_162646_wifi/meshes` | ok |
| same tokens | 20261214_161942_wifi: meshes equal to the Edge's, triangle by triangle | 11 | 11 of 11 | `quest/20261214_161942_wifi/meshes against quest/20261214_162646_wifi/meshes` | ok |
| headset alone | headset GPU against CPU, least | 3.5 | 3.548 | `the two sessions of 4 December` | ok |
| headset alone | headset GPU against CPU, most | 5.6 | 5.621 | `the two sessions of 4 December` | ok |
| sidebar 1 | the chair's tokens | 873 | 873 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| sidebar 1 | the chair's triangles | 184 | 184 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| sidebar 1 | the chair's file against its tokens | 19 | 18.78 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| sidebar 2 | the headset's CPU load while generating, before, % | 79 | 79 | `quest/20261204_152416_device (fps.csv, ondevice_timings.csv)` | ok |
| figure 9 | F-score, box | 0.35 | 0.3538 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, box | 43 | 43 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, lamp | 0.39 | 0.3887 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, lamp | 223 | 223 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, table | 0.39 | 0.3928 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, table | 350 | 350 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, chair | 0.32 | 0.3204 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, chair | 873 | 873 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, monitor | 0.31 | 0.31 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, monitor | 863 | 863 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, microwave | 0.24 | 0.2441 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, microwave | 480 | 480 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, bench | 0.12 | 0.1164 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, bench | 591 | 591 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, trash can | 0.18 | 0.1786 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, trash can | 842 | 842 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, bookcase | 0.06 | 0.0611 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, bookcase | 856 | 856 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, cylinder | 0.04 | 0.0367 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, cylinder | 360 | 360 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, laptop | 0.03 | 0.0326 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, laptop | 885 | 885 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| figure 9 | F-score, round table | 0.01 | 0.0103 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| figure 9 | tokens, round table | 333 | 333 | `analisi_passaggi_20261211/exp3/generations.json` | ok |
| fidelity | MeshInPainting, mean F-score of the inner six | 0.27 | 0.2722 | `quest/20261213_153943_wifi/edge_requests.csv` | ok |
| fidelity | MeshPad, mean F-score of the same six | 0.56 | 0.556 | `quest/20261126_111010_wifi/edge_requests.csv` | ok |
| fidelity | MeshPad, the six decoded one at a time, s | 102 | 101.98 | `meshpad_batch_20261125_161108/results.json` | ok |
| fidelity | MeshPad, the six decoded together, s | 40 | 39.82 | `meshpad_batch_20261125_161108/results.json` | ok |
| implementation | the larger GPU | RTX 3090 | NVIDIA GeForce RTX 3090, 23.6 GB | `paper_edge_rtx3090/system.json` | ok |
| implementation | RTX 3090 bandwidth, GB/s | 936 | 936 | `NVIDIA's specifications` | ok |
| where the time goes | RTX 3090 against the GT 1030, bandwidth (nearly 20 times) | 20 | 19.5 | `spec sheets` | ok |
| where the time goes | RTX 3090, replayed pass with one object, ms | 10 | 9.67 | `analisi_passaggi_rtx3090/exp2b.json` | ok |
| where the time goes | RTX 3090, replayed pass with 12 objects, ms | 11 | 10.7 | `analisi_passaggi_rtx3090/exp2b.json` | ok |
| figure 2 | RTX 3090: a pass with 12 objects, one object = 1 | 1.1 | 1.107 | `analisi_passaggi_rtx3090/exp2b.json` | ok |
| a larger GPU | old server's pass, ms (about 10) | 10 | 9.64 | `analisi_passaggi_rtx3090/before_step.json` | ok |
| a larger GPU | eager pass with one object, ms (graph saves little) | 11.3 | 11.27 | `analisi_passaggi_rtx3090/exp2b.json` | ok |
| a larger GPU | RoomOneBig, s | 22.1 | 22.107 | `paper_edge_rtx3090/rows1.json` | ok |
| a larger GPU | RoomEightBig, s | 5.0 | 5.032 | `paper_edge_rtx3090/rows8.json` | ok |
| a larger GPU | RoomTwelveBig, s | 3.7 | 3.663 | `paper_edge_rtx3090/rows12.json` | ok |
| a larger GPU | FirstLastTwelveBig, s | 0.04 | 0.0436 | `paper_edge_rtx3090/rows12.json` | ok |
| a larger GPU | RoomBeforeBig, s | 75 | 74.74 | `paper_edge_rtx3090/before.json` | ok |
| a larger GPU | WaitTourBig, s | 1.7 | 1.724 | `paper_edge_rtx3090/rows8.json` | ok |
| a larger GPU | the trash can of the 16-bit server, tokens | 8348 | 8348 | `paper_edge_rtx3090/before.json` | ok |
| a larger GPU | the same on the GT 1030, tokens | 841 | 841 | `paper_edge_20261214/before.json` | ok |
| a larger GPU | the trash can's time, s | 51 | 51.07 | `paper_edge_rtx3090/before.json` | ok |
| a larger GPU | the other 11 objects one at a time, s | 23.6 | 23.634 | `paper_edge_rtx3090/before.json` | ok |
| a larger GPU | from four places up, the room ends with the last arrival (22 s every 2 s; tour ends at ~25 s) | 25.5-27.0 | 25.5-27.0 | `paper_edge_rtx3090/rows4,8,12.json` | ok |
| a larger GPU | the engine's meshes, byte by byte, on the two GPUs (every configuration and repetition) | identical | identical | `paper_edge_rtx3090/_rows*/meshes, paper_edge_20261214/_rows8/meshes` | ok |
| limitations | token equality verified on | three GPUs | GT 1030, GTX 1080 Ti, RTX 3090 | `as above` | ok |
| sidebar | MeshInPainting, sketch: seconds per object, median | 2.2 | 2.192 | `rtx3090_paper_20261218_104917/mip/results.json` | ok |
| sidebar | MeshInPainting, sketch: ms per pass, median | 10.0 | 10.041 | `rtx3090_paper_20261218_104917/mip/results.json` | ok |
| sidebar | MeshInPainting, sketch: F-score, median | 0.27 | 0.2705 | `rtx3090_paper_20261218_104917/mip/results.json` | ok |
| sidebar | MeshInPainting, sketch: at the token limit | 0 | 0 | `rtx3090_paper_20261218_104917/mip/results.json` | ok |
| sidebar | MeshPad: seconds per object, median | 1.5 | 1.534 | `rtx3090_paper_20261218_104917/meshpad/results.json` | ok |
| sidebar | MeshPad: ms per pass, median | 6.7 | 6.669 | `rtx3090_paper_20261218_104917/meshpad/results.json` | ok |
| sidebar | MeshPad: F-score, median | 0.46 | 0.4579 | `rtx3090_paper_20261218_104917/meshpad/results.json` | ok |
| sidebar | MeshPad: at the token limit | 0 | 0 | `rtx3090_paper_20261218_104917/meshpad/results.json` | ok |
| sidebar | MeshPad: meshes over three seeds | 35 | 35 | `rtx3090_paper_20261218_104917/meshpad/results.json` | ok |
| sidebar | MeshPad: empty meshes | 1 | 1 | `rtx3090_paper_20261218_104917/meshpad/results.json` | ok |
| sidebar | MeshInPainting's trash can, tokens | 8348 | 8348 | `rtx3090_paper_20261218_104917/mip/results.json` | ok |
| sidebar | MeshInPainting's trash can does not decode | error | True | `rtx3090_paper_20261218_104917/mip/results.json` | ok |
| sidebar | mav2: seconds per object, median | 58 | 58.32 | `rtx3090_paper_20261218_104917/mav2/results.json` | ok |
| sidebar | mav2: ms per pass, median | 5.4 | 5.446 | `rtx3090_paper_20261218_104917/mav2/results.json` | ok |
| sidebar | mav2: F-score, median | 0.49 | 0.4888 | `rtx3090_paper_20261218_104917/mav2/results.json` | ok |
| sidebar | mav2: at the token limit | 6 | 6 | `rtx3090_paper_20261218_104917/mav2/results.json` | ok |
| sidebar | mav2: points sent | 2048 | 2048 | `rtx3090_paper_20261218_104917/mav2/results.json` | ok |
| sidebar | fastmesh: seconds per object, median | 6.8 | 6.779 | `rtx3090_paper_20261218_104917/fastmesh/results.json` | ok |
| sidebar | fastmesh: ms per pass, median | 4.6 | 4.552 | `rtx3090_paper_20261218_104917/fastmesh/results.json` | ok |
| sidebar | fastmesh: F-score, median | 0.62 | 0.6196 | `rtx3090_paper_20261218_104917/fastmesh/results.json` | ok |
| sidebar | fastmesh: at the token limit | 0 | 0 | `rtx3090_paper_20261218_104917/fastmesh/results.json` | ok |
| sidebar | fastmesh: points sent | 2048 | 2048 | `rtx3090_paper_20261218_104917/fastmesh/results.json` | ok |
| sidebar | mip_pc: seconds per object, median | 2.3 | 2.288 | `rtx3090_paper_20261218_104917/mip_pc/results.json` | ok |
| sidebar | mip_pc: ms per pass, median | 10.1 | 10.132 | `rtx3090_paper_20261218_104917/mip_pc/results.json` | ok |
| sidebar | mip_pc: F-score, median | 0.08 | 0.0785 | `rtx3090_paper_20261218_104917/mip_pc/results.json` | ok |
| sidebar | mip_pc: at the token limit | 3 | 3 | `rtx3090_paper_20261218_104917/mip_pc/results.json` | ok |
| sidebar | mip_pc: points sent | 2048 | 2048 | `rtx3090_paper_20261218_104917/mip_pc/results.json` | ok |
| sidebar | MeshAnything V2 with true points: points | 8192 | 8192 | `ubuntu3090_veri_20261217_234739/mav2` | ok |
| sidebar | MeshAnything V2 with true points: at the limit | 1 | 1 | `ubuntu3090_veri_20261217_234739/mav2` | ok |
| sidebar | MeshPad, a group of 12, s | 3.6 | 3.553 | `meshpad_batch_rtx3090/results.json` | ok |
| sidebar | MeshPad, a group of 12, same tokens as alone | 9 | 9 | `meshpad_batch_rtx3090/results.json` | ok |
| sidebar | MeshInPainting, 12 places, s | 3.7 | 3.663 | `paper_edge_rtx3090/rows12.json` | ok |
| sidebar | MeshPad's decoder against MeshInPainting's (more than twice) | 2.3 | 2.32 | `350 M (as in the text) / mip meta params_decoder` | ok |
