.. _quickstart_guide:

================
Quickstart guide
================

In this guide we make a first run with the example files shipped with ExoRad: the
target list ``examples/test_target.csv`` and the payload description
``examples/payload_example.xml``.

The target list
===============

``examples/test_target.csv`` is a complete example of one of the supported input
formats: a comma-separated table with the target information ExoRad needs. The
example uses a star as the target, but ExoRad works with any point source. The
file contains a single target, and if we want to run a whole list at once it is
enough to add rows to the CSV.

The payload description file
============================

``examples/payload_example.xml`` is an XML file describing the payload. The example
uses most of the options ExoRad supports, and each of them is covered in its own
page of this guide.

Before running, we need to set the ``ConfigPath`` value near the top of the file to
our ExoRad checkout, because this is how ExoRad knows where to find the payload
data files:

.. code-block:: xml

   <ConfigPath> /your_path/ExoRad
       <comment> Main directory for the configuration files </comment>
   </ConfigPath>

Your first run
==============

Now, from the checkout directory, we can run:

.. code-block:: console

   exorad -t examples/test_target.csv -p examples/payload_example.xml -o examples/first_run.h5

ExoRad analyses ``test_target.csv`` with the ``payload_example.xml`` payload and
writes the results to ``examples/first_run.h5``, together with a copy of the two
input files for reproducibility.

``exorad --help`` prints the full list of flags. The most useful ones are:

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Flag
     - Description
   * - ``-p``, ``--payload``
     - input payload description file
   * - ``-t``, ``--targetList``, ``--target-list``
     - input target list file
   * - ``-o``, ``--output``
     - output HDF5 file
   * - ``-c``, ``--full-contrib``
     - keep every contribution to the signal in the output
   * - ``-P``, ``--plot``
     - save diagnostic plots
   * - ``-n``, ``--nThreads``, ``--n-threads``
     - number of threads for parallel processing
   * - ``-d``, ``--debug``
     - log to the screen
   * - ``-l``, ``--log``
     - also write the log to a file
   * - ``--version``
     - print the ExoRad version and exit

Producing some plots
====================

If we add ``-P``, ExoRad also saves the diagnostic plots: one PNG per target plus
one for the instrument efficiency:

.. code-block:: console

   exorad -t examples/test_target.csv -p examples/payload_example.xml -o examples/first_run.h5 -P

.. image:: _static/efficiency.png
   :width: 600

The efficiency plot shows the detector quantum efficiency, the optical
transmission and the resulting photon conversion efficiency over the simulated
wavelength range.

.. image:: _static/myTest.png
   :width: 600

The per-target plot has one panel for the signal (contributions below
:math:`10^{-3}` are clipped) and one for the noise budget (contributions below
:math:`10^{-7}` are clipped).

If we already have an output file, we can plot it again with ``exorad-plot``:

.. code-block:: console

   exorad-plot -i examples/first_run.h5 -o examples/plots

``exorad-plot`` accepts a range or a list of target indices, or a target name.
Let's see an example for each case:

.. code-block:: console

   exorad-plot -i examples/first_run.h5 -o examples/plots -n 0          # the first target
   exorad-plot -i examples/first_run.h5 -o examples/plots -n 0:1        # a range
   exorad-plot -i examples/first_run.h5 -o examples/plots -n 1,2,50     # a list
   exorad-plot -i examples/first_run.h5 -o examples/plots -t myTest     # by name
