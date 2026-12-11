.. _introduction:

============
Introduction
============

Overview
========

ExoRad 2 is a generic **point-source radiometric model**. We give it a target and
an instrument description, and it estimates the performance of the observation:
the signal collected from the star and from every diffuse background, the detector
timing, the photometric apertures, the wavelength bins and the full noise budget.

ExoRad does not simulate the time-domain focal plane. If this is what we
need, we can use `ExoSim 2 <https://exosim2-public.readthedocs.io/>`__, which uses
ExoRad as its radiometric core.

Key concepts
============

Task-based architecture
-----------------------

Every step of the pipeline is a :class:`~exorad.tasks.task.Task`. When we call a
task, it checks its keyword inputs, fills in the defaults, runs and returns an
output. This way the tasks can be composed into different workflows, tested in
isolation and replaced without touching the rest of the code.

The main ones are :class:`~exorad.tasks.loadOptions.LoadOptions`, which parses the
payload XML, and :class:`~exorad.tasks.instrumentHandler.PreparePayload`, which
builds the instrument model. Then :class:`~exorad.tasks.targetHandler.LoadTargetList`
reads the target list and :class:`~exorad.tasks.loadSource.LoadSource` attaches the
stellar SED to each target. :class:`~exorad.tasks.foregroundHandler.EstimateForegrounds`
builds the diffuse radiances, and
:class:`~exorad.tasks.propagateLight.PropagateTargetLight` and
:class:`~exorad.tasks.propagateLight.PropagateForegroundLight` propagate the light
to the detector. Finally :class:`~exorad.tasks.noiseHandler.EstimateNoise` computes
the noise budget.

To run all these steps for one target we can use
:class:`~exorad.tasks.targetHandler.ObserveTarget`, which chains them.
:class:`~exorad.tasks.targetHandler.ObserveTargetlist` does the same for a whole
list of targets, optionally in parallel.

Point-source model
------------------

All targets are treated as **point sources**, which means that the instrument does
not resolve them. This is a good approximation for stars (including transit
hosts), distant galaxies and other compact objects. The PSF sets how the flux of
the point source spreads over the pixels, while the geometry of an extended object
is not modelled.

Units everywhere
----------------

The numerical values with a ``unit`` attribute in the payload file become
:class:`astropy.units.Quantity` objects, and the units are carried through the
whole calculation. So, be careful to keep them consistent when editing the
configuration files.

The simulation workflow
=======================

.. image:: _static/ExoRad-scheme.png
   :width: 600
   :alt: ExoRad workflow diagram

Load and build the payload
--------------------------

:class:`~exorad.tasks.instrumentHandler.PreparePayload` reads the payload
description, which is either an XML file parsed by
:class:`~exorad.tasks.loadOptions.LoadOptions`, or an ``.h5`` file with an
already-built payload. If it is an XML file, it runs
:class:`~exorad.tasks.instrumentHandler.BuildChannels`, which builds each
:class:`~exorad.models.instruments.photometer.Photometer` or
:class:`~exorad.models.instruments.spectrometer.Spectrometer`, with its wavelength
bins, the optical-path transmission, the instrument self-emission and the pixel
response. The built payload can be written to the output file and reloaded later.
We'll see later how to prepare it in :ref:`prepare_payload` and
:ref:`prepare_optics`.

Load the target list
--------------------

:class:`~exorad.tasks.targetHandler.LoadTargetList` reads the
:ref:`target list <targetlist>`, which contains the stellar parameters (mass,
effective temperature, radius and distance) and, optionally, the sky coordinates.
More details are in :ref:`prepare_target`.

Prepare the source SED
----------------------

For every target, :class:`~exorad.tasks.loadSource.LoadSource` builds the
stellar spectral energy distribution. This can be a Planck black body, the
best-matching BT-Settl PHOENIX spectrum, or a SED supplied by the user
(:ref:`prepare_target`).

Estimate and propagate the foregrounds
--------------------------------------

:class:`~exorad.tasks.foregroundHandler.EstimateForegrounds` builds the
zodiacal and custom sky radiances on the common wavelength grid, and
:class:`~exorad.tasks.propagateLight.PropagateForegroundLight` propagates each
of them to the detector (:ref:`foregrounds`).

Propagate the target light
--------------------------

:class:`~exorad.tasks.propagateLight.PropagateTargetLight` integrates the
stellar SED through the optical transmission and the quantum efficiency to get a
photo-electron rate, and then scales it to the photometric aperture
(:ref:`estimate_signal`).

Estimate the noise
------------------

:class:`~exorad.tasks.noiseHandler.EstimateNoise` computes the detector timing
(:ref:`timing_model`), the :ref:`multiaccum` gains, the photon noise of every
signal, the dark-current and read noise, and combines them into ``total_noise``
(:ref:`total_noise`). Custom noise sources from the payload file are added last.

Save the results
----------------

Everything is written to a single HDF5 file, which contains the parsed payload, the
built instrument and one radiometric table per target. We describe it in
:ref:`outputs`.

Core data structures
====================

:class:`~exorad.models.signal.Signal`
   A wavelength-dependent quantity. It is made of a wavelength grid, a data array
   (1-D, or 2-D for a time-dependent signal) and a unit-aware rebinning. The
   subclasses fix the data unit: :class:`~exorad.models.signal.Sed`
   (:math:`W\,m^{-2}\,\mu m^{-1}`),
   :class:`~exorad.models.signal.Radiance` (per steradian) and
   :class:`~exorad.models.signal.CountsPerSeconds`.

:class:`~exorad.models.instruments.instrument.Instrument`
   The base of :class:`~exorad.models.instruments.photometer.Photometer` and
   :class:`~exorad.models.instruments.spectrometer.Spectrometer`. Each of them
   holds its output :class:`astropy.table.QTable`, a ``built_instr`` dictionary of
   cached quantities and an :class:`~exorad.models.optics.opticalPath.OpticalPath`.

:class:`~exorad.models.target.Target`
   Carries the star, the foreground models and, after the run, the radiometric
   table. The pipeline tasks attach its attributes.

Configuration files
===================

Payload description (XML)
-------------------------

.. code-block:: xml

   <root>
       <ConfigPath> /path/to/checkout </ConfigPath>

       <common>
           <wl_min unit="micron"> 0.5 </wl_min>
           <wl_max unit="micron"> 1.0 </wl_max>
           <sourceSpectrum> planck </sourceSpectrum>
       </common>

       <optics>
           <!-- shared telescope optics -->
       </optics>

       <channel> Spec
           <channelClass> Spectrometer </channelClass>
           <wl_min unit="micron"> 0.5 </wl_min>
           <wl_max unit="micron"> 1.0 </wl_max>
           <detector> <!-- ... --> </detector>
           <optics>   <!-- channel-specific optics --> </optics>
       </channel>
   </root>

The full details are in :ref:`prepare_payload`.

Target list (CSV)
-----------------

A comma-separated file, where the unit is part of the column name:

.. code-block:: text

   star name,star M [M_sun],star Teff [K],star R [R_sun],star D [pc],star magk
   MyStar,1.0,5778,1.0,10.0,5.0

The optional ``star ra [deg]`` and ``star dec [deg]`` columns feed the
position-dependent zodiacal model. A planet section can be added with
``planet <field> [<unit>]`` columns.

Best practices
==============

- **Reuse built payloads.** We can write the built instrument to HDF5 once and
  reload it for many target lists.
- **Parallelise.** The ``-n`` flag runs the targets concurrently.
- **Tune the SED grid.** ``<working_R>`` in the ``<common>`` section (default
  6000) trades accuracy for speed.
- **Start from the examples.** ``examples/payload_example.xml`` and
  ``examples/test_target.csv`` are a complete, working configuration.

Glossary
========

.. glossary::

   Channel
      One photometric or spectroscopic detector system.

   Frame time
      The detector readout cadence: an explicit ``frame_time``, or a fraction
      ``f_well_depth`` of the shortest saturation time in the channel.

   Multiaccum
      Fitting a ramp of non-destructive reads instead of a single CDS pair, to
      reduce the read-noise contribution.

   PCE
      Photon conversion efficiency: the product of the optical transmission and
      the quantum efficiency.

   Point source
      An object unresolved by the instrument.

   QE
      Quantum efficiency: the fraction of incident photons converted to
      photo-electrons.

   SED
      Spectral energy distribution: flux as a function of wavelength.

   Well depth
      The maximum charge a pixel can hold before it saturates.

References
==========

Mugnai et al., 2023, "ExoRad 2.0: The generic point source radiometric model".
*Journal of Open Source Software*, 8(89), 5348.
`doi:10.21105/joss.05348 <https://doi.org/10.21105/joss.05348>`__
