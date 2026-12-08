"""Scripted spectator demonstration. No API calls."""

from emergence.demo_voting import build_demo
from emergence.engine.game import GameEngine
from emergence.engine.models import Role
from emergence.engine.night import NightAction
from emergence.engine.voting import Vote


def open_night(game: GameEngine) -> None:
    game.start_day_vote()
    game.resolve_day_vote([Vote(p.player_id, None) for p in game.state.living_players])


def main() -> None:
    game = build_demo()
    players = game.state.players
    mafia = [p.player_id for p in game.state.living_mafia]
    doctor = next(pid for pid, player in players.items() if player.role == Role.DOCTOR)
    detective = next(pid for pid, player in players.items() if player.role == Role.DETECTIVE)
    target = next(pid for pid, player in players.items() if player.role == Role.VILLAGER)
    for guard in (target, None):
        open_night(game)
        game.mafia_message(mafia[0], f"I suggest {players[target].name}.")
        game.start_night_actions()
        actions = [NightAction(p, target) for p in mafia]
        actions.extend([NightAction(doctor, guard), NightAction(detective, mafia[0])])
        result = game.resolve_night(actions)
        public = result.public
        print(f"Night {public.cycle}")
        if public.eliminated_id is None:
            print("  Public | Nobody died.")
        else:
            print("  Public | Eliminated", players[public.eliminated_id].name)
            if public.revealed_role is not None:
                print("  Public | Role", public.revealed_role.value)
        clue = result.clue_for(detective)
        if clue is not None:
            print(
                "  Detective only |",
                players[clue.target_id].name,
                "is Mafia" if clue.is_mafia else "is not Mafia",
            )
        print("  Next phase |", game.state.phase.value, "cycle", game.state.cycle)
        if game.state.is_finished:
            break


if __name__ == "__main__":
    main()
