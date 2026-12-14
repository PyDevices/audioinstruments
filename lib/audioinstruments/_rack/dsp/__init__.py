# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""The DSP cores the modules are built from.

Cores on audiodsp: the VCO (OscillatorCore), the four ladders (LadderCore),
BiquadFilter, MultimodeFilter, BBDDelayCore, BBDChorusCore, EnsembleCore, ReverbCore,
SpringReverbCore, OverdriveCore, ModalResonatorCore, StringResonatorCore, the low-pass gates'
filters and the macro oscillator's chord and VA models. Cores in Python: the wave
blender, the acid filter and nonlinear two-pole filters, the
envelope and function generators, the sequencers, noise, sample and hold,
glide and the granular engine. docs/how-it-works/audiodsp.md says why each is where it is.
"""

from .._lazy import load as _load

_LAZY = {
    "AcidFilterCore": "ladder",
    "AmplifierCore": "amplifier",
    "AttenuverterCore": "function_generator",
    "BBDChorusCore": "chorus",
    "BBDDelayCore": "delay",
    "BiquadFilter": "biquad",
    "CMOSFilterCore": "twopole",
    "DrumSequencerCore": "sequencers",
    "EdgeDetector": "blocks",
    "EnsembleCore": "ensemble",
    "EnsembleLine": "ensemble",
    "EnvelopeCore": "envelope",
    "FunctionGeneratorCore": "function_generator",
    "GlideCore": "utility",
    "GranularCore": "granular",
    "LFOCore": "lfo",
    "LadderCore": "ladder",
    "LowPassGateCore": "lpg",
    "MacroOscillatorCore": "macro_oscillator",
    "ModalResonatorCore": "modal",
    "MultimodeFilter": "biquad",
    "NodeLadderCore": "ladder",
    "NodeOscillatorCore": "oscillator",
    "NoiseGenerator": "noise",
    "OscillatorCore": "oscillator",
    "OverdriveCore": "saturation",
    "PolyrhythmEngine": "sequencers",
    "PulseTrain": "sequencers",
    "PythonLadderCore": "ladder",
    "PythonOscillatorCore": "oscillator",
    "Ramp": "blocks",
    "ReverbCore": "reverb",
    "SallenKeyHPFCore": "twopole",
    "SallenKeyLPFCore": "twopole",
    "SampleAndHoldCore": "utility",
    "ShiftRegisterCore": "sequencers",
    "SpringReverbCore": "reverb",
    "StepSequencerCore": "sequencers",
    "StringResonatorCore": "modal",
    "WaveBlenderCore": "oscillator",
    "WavefolderCore": "wavefolder",
    "WestCoastCore": "west_coast",
    "analog_or_into": "function_generator",
    "bar_ratios": "modal",
    "damping_to_decay": "modal",
    "exp_segment": "blocks",
    "fast_tanh": "ladder",
    "invert_into": "utility",
    "linear_segment": "blocks",
    "membrane_ratios": "modal",
    "offset_into": "utility",
    "poly_blep": "oscillator",
    "resonance_to_q": "biquad",
    "ring_mod_into": "utility",
}

__all__ = sorted(_LAZY)


def __getattr__(name):
    # Keep the submodules available as attributes as well as the exports.
    if name not in _LAZY and name in _LAZY.values():
        return __import__(__name__ + "." + name, None, None, ("__name__",))
    return _load(__name__, _LAZY, name, globals())


def __dir__():
    return sorted(set(globals()) | set(__all__) | set(_LAZY.values()))
