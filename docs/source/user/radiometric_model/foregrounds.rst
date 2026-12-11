.. _foregrounds:

===========
Foregrounds
===========

.. role:: xml(code)
   :language: xml

Between the target and the detector there are diffuse sources, such as the
zodiacal light or, for a ground-based instrument, the sky background.
:class:`~exorad.tasks.foregroundHandler.EstimateForegrounds` builds them on the
common wavelength grid, and then
:class:`~exorad.tasks.propagateLight.PropagateForegroundLight` propagates them to
the detector (see :ref:`estimate_signal`).

Zodiacal light
==============

:class:`~exorad.models.foregrounds.zodiacalForeground.ZodiacalFrg` uses the
two-component model of Glasse et al. (2010), made of a scattered-sunlight term
and a thermal-emission term,

.. math::

   L_\lambda^{zodi} = A \left[\, 3.5\times10^{-14}\; B_\lambda(\lambda, 5500\,K)
                             + 3.58\times10^{-8}\; B_\lambda(\lambda, 270\,K)
                       \,\right]

in :math:`W\,m^{-2}\,\mu m^{-1}\,sr^{-1}`, with :math:`B_\lambda` the Planck
function. The scaling coefficient :math:`A` can be set in two ways.

Fixed coefficient
-----------------

.. code-block:: xml

   <foreground> zodiacal
       <zodiacFactor unit=""> 2.5 </zodiacFactor>
   </foreground>

Fitted from the pointing
------------------------

.. code-block:: xml

   <foreground> zodiacal
       <zodiacalMap unit=""> True </zodiacalMap>
   </foreground>

If the target has sky coordinates, ExoRad looks them up in
``exorad/data/Zodi_map.hdf5`` and takes the nearest value. This file is a grid of
coefficients fitted to the Kelsall et al. (1998) model for a 90° solar
elongation. The user can point to a custom map with ``custom_map_file``. If the
lookup fails, the model falls back to :math:`A = 0`.

Sky foreground
==============

:class:`~exorad.models.foregrounds.skyForegrounds.SkyForeground` reads a radiance
**and** a transmission from a data file:

.. code-block:: xml

   <foreground> sky
       <datafile> __ConfigPath__/data/sky_emission.csv </datafile>
   </foreground>

The file needs the columns ``Wavelength``, ``Radiance`` and ``Transmission``.
Radiance and transmission are both interpolated onto the common grid, and outside
the range of the file the radiance is filled with 0 and the transmission with 1.
The transmission also attenuates every source behind the sky layer, and it is
saved as ``skyTransmission``.

Propagation
===========

Foregrounds are propagated in order. Each one is attenuated by the transmission
of the layers in front of it, converted to a photo-electron rate over the pixel
solid angle and integrated over the bin. In the target table the signal of each
source appears as ``<name>_signal`` and its peak per-pixel rate as
``<name>_MaxSignal_inPixel``. Their photon noise is added to the budget like that
of any other signal.
