.. _photon_noise:

============
Photon noise
============

.. role:: xml(code)
   :language: xml

:func:`~exorad.models.noise.photon_noise` computes the Poisson noise of every
column of the target table whose name contains the lowercase word ``signal``.
These are ``instrument_signal`` (telescope self-emission), the foregrounds
(``skyFilter_signal``, ``zodi_signal``) and ``star_signal_inAperture``.

Model
=====

Photon counts follow Poisson statistics, so the count over one hour has a
variance equal to its mean. The noise on the count *rate* is then

.. math::

   \sigma_{phot} = \sqrt{\,G_{shot}\; S\; \frac{\mathrm{ct}}{\mathrm{hr}}\,}
   \quad\longrightarrow\quad \left[\frac{\mathrm{ct}}{\mathrm{s}}\right]

and ExoRad stores it multiplied by :math:`\sqrt{\mathrm{hr}}`, that is, as a
noise on a one-hour time scale (:math:`\mathrm{ct}\,s^{-1}\sqrt{\mathrm{hr}}`,
the unit shared by every per-source noise column). :math:`S` is the signal in the
bin and :math:`G_{shot}` is the :ref:`multiaccum` shot-noise gain.

Each contribution is written to its own column, for example
``instrument_signal_noise``, ``zodi_signal_noise`` and
``star_signal_inAperture_noise``.
:func:`~exorad.models.noise.photon_noise_variance` then sums their squares into
the photon-noise variance used by the :ref:`total noise <total_noise>`.

Photon-noise margin
===================

To add a design margin to the summed photon variance, the user can set the
``NoiseX`` key of the channel:

.. code-block:: xml

   <channel> channel_name
       <NoiseX unit=""> 0.4 </NoiseX>
   </channel>

The total noise then uses :math:`(1 + \mathrm{NoiseX})\,\mathrm{Var}[S]` for the
photon term. By default ``NoiseX`` is 0.
