"""The window's shell (spec 78.5): who the app is, an exception nobody caught, the language,
and the parts of the window that no feature owns.

- ``app_identity``: names, window icon and ``.desktop`` association.
- ``excepthook``: what the app does with an exception nobody caught (spec 27-5 R3).
- ``qt_log``: Qt's own messages in the log (spec 90 R7.2).
- ``language_install``: the language at startup and Qt's own texts in it (spec end).
- ``restart_notice``: the settings "Recarregar config.yaml" applies only after a restart.
- ``layout_controller``: which panels show, their widths and the window state (QSettings).
- ``focus_controller``: the tab order and the Ctrl+1..4 jumps (spec 19 R4).
- ``first_run``: the first run and a missing project folder (spec 18 R5).
- ``busy``: what runs now, in the busy toast (spec 15 R2, spec 130 R3).
- ``help_controller``: the "Ajuda" menu (spec 18 R1).
- ``welcome_controller``: the "Primeiros passos" window (spec 131).
- ``empty_hint``: the line and the cards of the empty workspace (spec 131).
- ``start_controllers``: builds those three controllers.
- ``palette_controller``: the command palette's rows and what choosing one does (spec 18 R2).
- ``palette_figures``: its "# Gráficos" group, the figures of the "Gráficos" tab (spec 140).
"""
