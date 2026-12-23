# Race Theatre

Start **Launch F1 Sim.cmd** from the main checkout. In **Replay → Session replay**, choose **Ride Monza ’25** if the 2025 Italian Grand Prix race is in the active archive. Otherwise select a saved session with car and position telemetry. A timing-only download keeps the original running order, events and lap chart.

![Chase camera in the 2026 Qatar Grand Prix replay](images/app/race-theatre.jpg)

Pilot builds must use the standard cars only, under the pilot's no-branding rule. The McLaren model below is a source-checkout extra: `portable_app/web/mcl39.glb` is ignored by Git and the replay falls back to the standard cars when it is absent. The build script copies the whole `portable_app\web` folder, so move `mcl39.glb` out of it before building a pilot release.

[Watch the Monza launch and first chicane](design/screenshots/theatre-mcl39-monza.mp4). This silent 12-second clip uses the archived 2025 Norris lap and three camera angles. It was rendered frame by frame.

## McLaren cockpit (source checkout only)

![Norris cockpit at Monza](design/screenshots/theatre-mcl39-cockpit.jpg)

**Ride Monza ’25** opens on Norris. Select Norris or Piastri in a 2025 session with **Balanced** or **High detail** to see the MCL39 concept badge. The halo, suspension, body and tyres come from the imported model. The steering wheel and telemetry display are custom. The two drivers share the concept livery. Other teams, other seasons, Performance mode and missing assets use the standard cars.

[McLaren MCL39 by shunqi](https://sketchfab.com/3d-models/f1-2025-mclaren-mcl39-c6194270002b401bb25be7e35ab56e34) is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source GLB](https://huggingface.co/Kishorer75/f1-garage-madring/blob/main/f1_2025_mclaren_mcl39.glb) has SHA-256 `51485dc78941018ff6ee9211aed3e609a70513615c12762835d43271e81abf19`. To reproduce the optimised mesh with Blender 5.2, run the following from the checkout with a fresh output path.

```powershell
& 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe' --background --factory-startup --disable-autoexec --python-exit-code 2 --python scripts/prepare_mcl39.py -- "$HOME/Downloads/f1_2025_mclaren_mcl39.glb" "$env:TEMP/mcl39-review.glb"
```

The converter aligns and simplifies the geometry, removes small details, compresses textures and splits the wheels for steering and rotation. The renderer adjusts tyre reflections. The local GLTFLoader and triangle conversion helper are adapted from Three.js r160 under the same MIT licence as the renderer.

## Graphics settings

- **Balanced** starts with environment reflections, dynamic shadows, textured asphalt and a working 3D wheel display.
- **High detail** increases shadow resolution and enables two rear-facing cameras in cockpit view. Both mirrors add rendering work. Use Balanced if motion becomes uneven.
- **Performance** reduces pixel density and disables dynamic shadows, environment reflections, spray and head movement. The instrument display and basic rain remain.

Changing the preset rebuilds the scene at the same time. The helmet, suspension links, halo, gloves, steering wheel, tyre rotation and painted panels are generated from a shared original car model. Steering, wheel rotation, driver movement and the passing side are estimates. The pit facade and grid markers are specific to the Italian Grand Prix layout and their dimensions are illustrative.

## Riding onboard

- Select a driver in the tower or driver menu. Switch between cockpit, T-cam, chase, helicopter, trackside and map without changing the clock. Expand fills the application window. Escape restores it.
- Space toggles playback. Left and right jump laps. Hold Shift to move ten seconds. Comma and full stop change speed. **Next on track** looks for a later recorded stint or lap, wrapping to the first available sample.
- Read speed, gear and RPM on the dash. The lower bars show brake activation in red and throttle in green. Brake is a switch, not pressure. Instruments operate up to 4×. Engine sound is optional and synthesised from recorded RPM and throttle up to 2×.
- **Close racing** finds sustained proximity for the selected driver. Choose a moment to start ten seconds before closest approach, then press Play. **Swap cars** preserves the time. Separation is straight-line distance, so this can include lapped cars and parallel parts of a circuit. It does not establish a pass.

![Chase camera](design/screenshots/theatre-v2-chase.jpg)

## Footage and radio

Open **Footage & team radio**. Load a local browser-compatible recording you have permission to use. The file stays on the device and is released on removal or session change. Enter the video timestamp in seconds corresponding to the start of the replay. For example, enter 135 for lights out at 2 minutes 15 seconds. Enter −60 if the clip begins one minute into the replay. A single offset works best with continuous recordings. Broadcast cuts can require manual realignment. At speeds above 4× the player seeks through the recording.

**Find OpenF1 radio** is an optional online lookup. A unique session of the same type within three hours of the archive's first lap is required. The UTC origin comes from the archived Date and SessionTime fields. Only clips for recorded drivers inside the replay interval are offered. Selecting one moves to the driver and starts at 1×. Choose onboard only, all drivers or off. Simultaneous clips cannot all play. Coverage and timestamp precision vary. Playback streams the published MP3 from the F1 timing host. There is no F1 TV login or stream extraction.

## Reconstruction limits

The WebGL scene uses a closed spline through the saved circuit outline and an illustrative 16 m road. Elevation comes from archived Z readings near each point, sampled from up to five drivers. The profile uses local medians, a smoothed start/finish seam and a flat fallback when coverage is under 85%, the grade is implausible or vertical variation is negligible. Overlapping roads, bridges and elevation errors can still affect the reconstruction. Banking and actual track width are unavailable.

The latest recorded rainfall flag drives rain, wet surface shading and reduced visibility for up to three minutes per observation. Spray is estimated from car speed. This models neither rainfall intensity nor drying time. The sky and sun direction are illustrative. To see a wet interval, load the 2025 British Grand Prix race and seek to 20:30.

![Wet Silverstone replay](design/screenshots/theatre-v2-silver.jpg)

Kerbs, stands, vegetation, standard cars and camera mounts are procedural. Heading is inferred from movement and the circuit tangent. Position samples are resampled every half second and interpolated between frames. When two recorded paths come within 6.4 m, the renderer plans separate lines and eases the cars across over 1.25 seconds. A final check separates overlapping car bodies at tight bends. The passing side and steering are illustrative. Close approaches can include lapped traffic or timing noise. Cars may still shift abruptly at pit entries, crossovers or in dense packs. This affects the 3D scene only. The map, telemetry and timing keep their original data. Use the timing data for analysis. Missing on-track positions show a gap. The map remains available without WebGL.

The renderer loads the local Three.js 0.160.0 classic build on demand for file-based WebView2 and loopback browser use. Its MIT licence is included in portable_app/web/three.LICENSE.txt. The replay reads the selected workspace and does not generate forecasts or modify archived inputs.
