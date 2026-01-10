# Ported strategies from various sources
from strategies.ported.head_and_shoulders import HeadAndShouldersStrategy, InverseHeadAndShouldersStrategy
from strategies.ported.double_top_bottom import DoubleTopStrategy, DoubleBottomStrategy
from strategies.ported.doji_hammer import DojiStrategy, HammerStrategy
from strategies.ported.engulfing import BullishEngulfingStrategy, BearishEngulfingStrategy
from strategies.ported.volume_patterns import VolumeSpikeStrategy, VolumeBreakoutStrategy
from strategies.ported.triangle_flag import TriangleFlagStrategy, InverseTriangleFlagStrategy

__all__ = [
    'HeadAndShouldersStrategy',
    'InverseHeadAndShouldersStrategy',
    'DoubleTopStrategy',
    'DoubleBottomStrategy',
    'DojiStrategy',
    'HammerStrategy',
    'BullishEngulfingStrategy',
    'BearishEngulfingStrategy',
    'VolumeSpikeStrategy',
    'VolumeBreakoutStrategy',
    'TriangleFlagStrategy',
    'InverseTriangleFlagStrategy',
]
