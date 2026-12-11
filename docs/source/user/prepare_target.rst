.. _prepare_target:

.. role:: xml(code)
    :language: xml

==================
Prepare the target
==================

Load the target list
====================

The targets to observe are listed in the :ref:`target list <targetlist>`.
:class:`~exorad.tasks.targetHandler.LoadTargetList` reads it and picks the parser
from the file: ``.csv`` (with the Ariel MRS variant as a fallback), ``.xlsx``, or
a :class:`astropy.table.QTable` passed directly. An example is in
``examples/test_target.csv``.

Now each target needs to be prepared for the observation.
:class:`~exorad.tasks.targetHandler.PrepareTarget` does this by creating the
empty channel tables from the built payload.

Load the source
===============

Every target needs a stellar spectrum. We choose one of four source types in the
:xml:`<common>` section of the payload file, under :xml:`<sourceSpectrum>`, and
:class:`~exorad.tasks.loadSource.LoadSource` attaches the resulting
:class:`~exorad.models.signal.Sed` to the target.

**Planck** is a black body at the target temperature
(:func:`~exorad.utils.exolib.planck`):

.. code-block:: xml

   <sourceSpectrum> planck </sourceSpectrum>

**PHOENIX** is the best-matching BT-Settl PHOENIX spectrum, taken from a directory
of ``*.BT-Settl.spec.fits.gz`` files (from the `PHOENIX database <database_>`__).
The directory can also be set with the ``PHOENIX_PATH`` environment variable. If
the target temperature falls outside the grid, ExoRad falls back to a black body.

.. code-block:: xml

   <sourceSpectrum> phoenix
       <StellarModels> path/to/phoenix </StellarModels>
   </sourceSpectrum>

**Custom** is a SED supplied by the user, as an ECSV file with ``Wavelength`` and
``Sed`` columns (see ``examples/customsed.csv``):

.. code-block:: xml

   <sourceSpectrum> custom
       <CustomSed> __ConfigPath__/examples/customsed.csv </CustomSed>
   </sourceSpectrum>

**Downloaded SED** means that the spectrum is fetched from an online model grid at
run time by :class:`~exorad.tasks.downloadSed.DownloadSed`, so we do not need a
local PHOENIX directory. There are two backends, chosen with ``SedModel``:

- ``phoenix-aces``, which is PHOENIX-ACES-AGSS-COND-2011 from the Göttingen
  server;
- any `SVO <https://svo2.cab.inta-csic.es/theory/newov2/>`__ model name
  (``bt-settl``, ``bt-settl-cifist``, ``bt-nextgen-agss2009``, …). The default is
  ``bt-settl-cifist``, and :func:`~exorad.tasks.downloadSed.get_svo_models` lists
  the available names.

.. code-block:: xml

   <sourceSpectrum> sed
       <SedModel> bt-settl-cifist </SedModel>
   </sourceSpectrum>

ExoRad selects the nearest grid point to the temperature, surface gravity and
metallicity of the target, scales the SED by :math:`(R/D)^2`, and converts the SVO
wavelengths from air to vacuum (Ciddor 1996). The files are cached in the astropy
download cache, so repeated runs do not download them again. On **any**
failure (no network, an unreachable service or a parameter outside the grid)
ExoRad uses a Planck spectrum instead, with a warning.
This route uses only the standard library and astropy, and ExoSim 2 is not
required.

Foregrounds
===========

The diffuse light between the telescope and the target is added by
:class:`~exorad.tasks.foregroundHandler.EstimateForegrounds`. It reads the ordered
list of :xml:`<foreground>` entries in the :xml:`<common>` section and picks a
handler for each. **Order matters**, because a foreground can carry a transmission
that filters the sources in front of it.

The physics of the zodiacal model and of the custom sky foreground is covered in
:ref:`foregrounds`. In short:

.. code-block:: xml

   <common>
       <foreground> zodiacal
           <zodiacFactor> 2.5 </zodiacFactor>
       </foreground>
       <foreground> skyFilter
           <datafile> __ConfigPath__/examples/modtran_38km_sun_180az_55zd_los_45zd.csv </datafile>
       </foreground>
   </common>

For a ``zodiacal`` foreground the name is significant, because it selects the
model. For a custom sky foreground the name is just a label. ``payload_example.xml``
uses a Modtran atmospheric simulation as a custom foreground called
``skyFilter``.

.. _database: https://phoenix.ens-lyon.fr/Grids/BT-Settl/CIFIST2011_2015/FITS/
