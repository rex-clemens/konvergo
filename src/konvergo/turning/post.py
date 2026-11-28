"""Post-processeurs : transforment une gamme en programme pour une commande.

Un post-processeur est un objet avec `id`, `name`, `extension` et une méthode
`render(plan, program_number, title) -> str`. Les extensions peuvent en
ajouter (voir docs/extensions.md).
"""

from __future__ import annotations

import unicodedata

from konvergo.turning.planner import Move, Plan, ThreadCycle


def clean_comment(text: str) -> str:
    """Commentaire compatible avec les commandes anciennes : ASCII, majuscules, sans parenthèses."""
    text = text.replace("Ø", "D").replace("×", "X")
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return ascii_text.upper().replace("(", "").replace(")", "").strip()


def fmt(v: float) -> str:
    out = f"{v:.3f}"
    return "0.000" if out == "-0.000" else out


class IsoFanucLathe:
    """Tour 2 axes, code ISO de type Fanuc : X en diamètre, avance en mm/tr (G99)."""

    id = "iso-fanuc"
    name = "ISO tour 2 axes (type Fanuc, X diamètre, G99)"
    extension = ".nc"

    def render(self, plan: Plan, program_number: int = 1, title: str = "") -> str:
        opts = plan.machine.get("post", {})
        comments = bool(opts.get("comments", True))
        c = (lambda t: f" ({clean_comment(t)})") if comments else (lambda t: "")
        lines = ["%", f"O{program_number:04d}" + (c(title) if title else "")]
        if comments:
            st = plan.stock
            lines += [
                f"({clean_comment('Matière ' + plan.material.get('name', plan.material_id))})",
                f"(BRUT D{st.diameter:g} L{st.length:g} - Z0 FACE FINIE - X EN DIAMETRE)",
                "(GENERE PAR KONVERGO - SIMULER ET VERIFIER AVANT USINAGE)",
            ]
        lines.append("G21 G40 G99 G97" if opts.get("emit_g21", True) else "G40 G99 G97")
        for op in plan.operations:
            pos = int(op.tool.get("position", 1))
            lines.append(f"N{op.phase}" + c(op.name))
            lines.append(f"T{pos:02d}{pos:02d}" + c(op.tool.get("name", op.tool_id)))
            lines.append(f"G97 S{op.rpm} M03")
            lines.append("M08")
            feed_done = False
            for mv in op.moves:
                if isinstance(mv, ThreadCycle):
                    lines += self.thread_cycle(mv)
                    continue
                words = ["G00" if mv.rapid else "G01", f"X{fmt(mv.x)}", f"Z{fmt(mv.z)}"]
                if not mv.rapid and not feed_done:
                    words.append(f"F{op.feed:.3f}")
                    feed_done = True
                lines.append(" ".join(words))
            lines += ["M09", "M05"]
        lines += ["M30", "%"]
        return "\n".join(lines) + "\n"

    @staticmethod
    def thread_cycle(c: ThreadCycle) -> list[str]:
        """G76 à deux blocs (Fanuc 0i / GSK 980) : P(m)(r)(a) Q(dmin) R(d) / X Z R P(k) Q(Δd) F(pas)."""
        return [
            f"G76 P{c.finishing_passes:02d}00{c.angle:02d} Q{round(c.min_depth * 1000)} R{c.finish_allowance:.3f}",
            f"G76 X{fmt(c.x_root)} Z{fmt(c.z_end)} R0 P{round(c.height * 1000)} "
            f"Q{round(c.first_depth * 1000)} F{c.pitch:.3f}",
        ]


BUILTIN_POSTPROCESSORS = [IsoFanucLathe()]
