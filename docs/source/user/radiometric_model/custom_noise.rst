.. _custom_noise:

============
Custom noise
============

.. role:: xml(code)
   :language: xml

Some noise sources are not modelled by ExoRad, for example pointing jitter, a
gain instability or a flat systematic floor. The user can add them from the
payload file with the :xml:`<customNoise>` key. The key is read by
:func:`~exorad.models.noise.add_custom_noise`, and the sources are combined into
``total_noise`` in quadrature.

Where to put it
===============

- In :xml:`<common>`, if the source affects every channel.
- In a :xml:`<channel>` block, if it affects only that channel.

If both are present, both are applied, common first.

Constant value
==============

The most common form is a single number in **parts per million**, with a name.

.. code-block:: xml

   <common>
       <customNoise> 20
           <name> gain </name>
       </customNoise>
   </common>

ExoRad stores it as :math:`20 \times 10^{-6}\,\sqrt{\mathrm{hr}}` on every
wavelength bin, in a ``gain_noise`` column, and adds it to ``total_noise``.

Several sources
===============

To add more than one source, we repeat the tag. The entries collapse into an
ordered set, and each of them is added separately:

.. code-block:: xml

   <common>
       <customNoise> 20 <name> gain </name> </customNoise>
       <customNoise> 30 <name> jitter_floor </name> </customNoise>
   </common>

Wavelength-dependent
====================

A ``customNoise`` entry can also carry a ``data`` table with a ``Wavelength``
column and one noise column. In this case the noise is rebinned onto the channel
grid. This form is rarely used, and it is not what the Ariel payloads
configure.
