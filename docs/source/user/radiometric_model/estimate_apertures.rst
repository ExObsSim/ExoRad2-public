.. _estimate_apertures:

=========
Apertures
=========

.. role:: xml(code)
   :language: xml

The **window size**, in pixels, is the number of pixels over which the signal is
integrated, and also the number over which the dark-current and read noise
accumulate. It is computed during the instrument build and stored in the
``WindowSize`` column, so the noise stage only needs to read it back.

Pixel solid angle
=================

To compute the diffuse light we need the solid angle that a pixel subtends on the
sky. For an on-axis elliptical aperture with focal ratios :math:`F_x` and
:math:`F_y`, :func:`~exorad.utils.exolib.OmegaPix` evaluates the closed-form
result of Conway (2010),

.. math::

   \Omega_{pix} = 2\pi - \frac{4 h b}{a\sqrt{h^2 + a^2}}\;
                  \Pi\!\left(\alpha^2,\, k^2\right)

with :math:`a = 1/(2 F_{min})`, :math:`b = 1/(2 F_{max})`, :math:`h = 1`,
:math:`\alpha^2 = 1 - (b/a)^2`, :math:`k^2 = (a^2 - b^2)/(h^2 + a^2)` and
:math:`\Pi` the complete elliptic integral of the third kind. For a circular
aperture (:math:`F_x = F_y`) this reduces to
:math:`2\pi\,[1 - \cos(\arctan(1/2F))]`.

Photometer window
=================

``Photometer._windows_size`` supports two ways of describing the window.

Fixed radius
------------

.. code-block:: xml

   <aperture>
       <radius unit=""> 9.24 </radius>          <!-- in units of F-lambda -->
       <apertureCorrection unit=""> 0.91 </apertureCorrection>
   </aperture>

With ``radius`` :math:`r` in units of :math:`F\lambda`, the window is

.. math::

   W = r^2\;\frac{F_x\,\lambda \; F_y\,\lambda}{\delta_{pix}^2}

(for a pixel-based PSF the radius is already in pixels and :math:`W = r^2`).
``apertureCorrection`` is the fraction of the PSF inside that radius, and it
multiplies the signal in :ref:`estimate_signal`.

Encircled energy
----------------

.. code-block:: xml

   <aperture>
       <EnE unit=""> 0.83 </EnE>
   </aperture>

In this case ExoRad solves for the radius that contains the requested encircled
energy. :func:`~exorad.utils.exolib.find_aperture_radius` grows an elliptical
aperture over the PSF image and computes the enclosed fraction with
:func:`~exorad.utils.exolib.encircled_energy` (``photutils`` elliptical-aperture
photometry normalised by the PSF sum). Then it interpolates to the target
encircled energy. The window is the circular area of that radius,

.. math::

   W = \pi\, r^2\;\frac{F_x\,\lambda \; F_y\,\lambda}{\delta_{pix}^2}

(:math:`W = \pi r^2` for a pixel-based PSF), and ``EnE`` is used as the aperture
correction on the signal.

PSF read as ExoSim reads it
---------------------------

To use the same PSF in ExoRad and in ExoSim 2, the ``<PSF>`` can be given with
``<format>exosim</format>``. The file is an HDF5 file in the PAOS layout, with one
group per wavelength in micron, each holding ``amplitude``, ``dy``, ``dx`` and
``wl``. :func:`~exorad.utils.psf_exosim.exosim_psf` reads it exactly as ExoSim 2
does:

.. code-block:: xml

   <PSF> path/to/psf.h5
       <format> exosim </format>
       <oversampling> 3 </oversampling>   <!-- sub-pixels per pixel, default 3 -->
   </PSF>

Each sample of the file is the energy in its cell. The images are rebinned
exactly onto sub-pixels of :math:`\delta_{pix}` divided by the oversampling, so
the energy is conserved. Between the sampled wavelengths they are interpolated
linearly, and outside them they are stretched in proportion to the wavelength.
The pixel response is a box of one pixel, so the peak of the PRF is the largest
fraction of the energy that a pixel can collect over the sub-pixel phases.

Array axis 0 is :math:`y` (the spatial direction of a spectrometer) and axis 1 is
:math:`x`. For a spectrometer, the pixel-response gain is the peak of the spatial
profile, that is, of the PSF summed along the dispersion. ExoRad does not know
the detector size, so the window covers the whole file array and no energy is
cut. The older ``paos`` format reads another HDF5 layout (with ``extent`` and
``fratio``) and has not changed.

Spectrometer window
===================

:func:`~exorad.models.instruments.spectrometer.Spectrometer.builder` builds the
window as the product of a **spectral** extent and a **spatial** extent, both in
pixels:

.. math::

   W = W_{spectral}\; \cdot\; W_{spatial},
   \qquad
   W_{spatial} = \frac{2\, r\, F_y\, \lambda}{\delta_{pix}}

- :math:`W_{spectral}` is the width of the bin in pixels, from the wavelength
  solution (the pixels between the bin edges).
- :math:`r` is the aperture radius in units of :math:`F\lambda`. By default it
  is the Airy first null, :math:`r = 1.22`. If there is an :xml:`<EncESolution>`
  data file (columns ``Wavelength``, ``EE``), it is read as :math:`r(\lambda)`.

The user can override either extent for each channel:

.. code-block:: xml

   <window_spatial_scale  unit=""> 1.5 </window_spatial_scale>   <!-- multiply W_spatial -->
   <window_spatial_pixel  unit=""> 8  </window_spatial_pixel>    <!-- set W_spatial outright -->
   <window_spectral_pixel unit=""> 1  </window_spectral_pixel>   <!-- set W_spectral outright -->

A :xml:`<WFErms>` key also applies a Strehl factor
:math:`e^{-(2\pi\,\mathrm{WFErms}/\lambda)^2}` to the pixel-response gain used
for the per-pixel signal.
