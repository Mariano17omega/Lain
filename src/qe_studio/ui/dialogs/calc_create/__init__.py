"""The "Criar cálculo" window (spec 26): ``dialog`` (the two steps), ``setup_page`` (step 1),
``tabs_page`` (step 2: a tab per file, "Arquivos", "Descrição"), ``form`` / ``kmesh`` (the fields),
``kpath_editor`` (the band path's text), ``preview`` (the files as they will be written),
``type_cards`` (step 1's types), ``tab_segments`` / ``file_pane`` / ``warning_list`` (step 2's tabs and
warnings, spec 139) and ``labels`` (message lines)."""

from .dialog import CalcCreateDialog, CreateRequest

__all__ = ["CalcCreateDialog", "CreateRequest"]
