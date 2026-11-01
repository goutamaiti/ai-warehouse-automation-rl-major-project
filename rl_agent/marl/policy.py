"""PPO's network, split so the critic can see more than the actor.

This is what makes the method MAPPO: centralised training, decentralised execution.
During training the critic reads the robot's own view plus a bird's-eye summary of
the floor, and uses it to judge how well things are going. The actor reads only the
robot's own view, so nothing global can reach a decision at run time. A test proves
it. IPPO is the identical network with the summary blanked, so the only difference
between the two arms is what the critic sees.
"""

from __future__ import annotations

import torch
from stable_baselines3.common.policies import ActorCriticPolicy
from torch import nn

from .observation import LOCAL_SIZE


def _layers(size: int, hidden: list[int], activation) -> tuple[nn.Sequential, int]:
    parts: list[nn.Module] = []
    for width in hidden:
        parts += [nn.Linear(size, width), activation()]
        size = width
    return nn.Sequential(*parts), size


class SplitExtractor(nn.Module):
    def __init__(self, full_size: int, local_size: int, net_arch: dict, activation) -> None:
        super().__init__()
        self.local_size = local_size
        self.policy_net, self.latent_dim_pi = _layers(local_size, net_arch["pi"], activation)
        self.value_net, self.latent_dim_vf = _layers(full_size, net_arch["vf"], activation)

    def forward(self, features: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        return self.forward_actor(features), self.forward_critic(features)

    def forward_actor(self, features: torch.Tensor) -> torch.Tensor:
        return self.policy_net(features[..., : self.local_size])

    def forward_critic(self, features: torch.Tensor) -> torch.Tensor:
        return self.value_net(features)


class SplitPolicy(ActorCriticPolicy):
    def __init__(self, *args, local_size: int = LOCAL_SIZE, **kwargs) -> None:
        self.local_size = local_size
        super().__init__(*args, **kwargs)

    def _build_mlp_extractor(self) -> None:
        self.mlp_extractor = SplitExtractor(
            self.features_dim, self.local_size, self.net_arch, self.activation_fn
        ).to(self.device)

    def _get_constructor_parameters(self) -> dict:
        parameters = super()._get_constructor_parameters()
        parameters["local_size"] = self.local_size
        return parameters
