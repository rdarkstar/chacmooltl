# Code signing policy / Política de firma de código

*[Español abajo](#español)*

Free code signing provided by [SignPath.io](https://about.signpath.io/),
certificate by [SignPath Foundation](https://signpath.org/).

> **Status:** the application to the SignPath Foundation open source program
> has been submitted. Until it is approved, Windows downloads are not signed.

## What is signed

Only the Windows portable package of Chac Mool Messenger
(`ChacMool-<version>-windows.zip`), published on the
[Releases page](https://github.com/rdarkstar/ChacMool/releases). The files
signed with the project's certificate are the ones built from this
repository, such as the launcher `Chac Mool.exe`.

Third-party components included in the package (Python, GTK and the other
MSYS2 libraries) are distributed as published by their own projects and are
not represented as Chac Mool code.

## How releases are built

- Every Windows package is built by GitHub Actions on GitHub-hosted runners,
  from the public source in this repository
  ([`.github/workflows/windows-portable.yml`](.github/workflows/windows-portable.yml),
  [`packaging/windows/`](packaging/windows/)).
- Only builds of a version tag (`v*`) are submitted for signing. Each signing
  request is approved manually by an approver.
- The product name and version stored in the signed files come from the
  program itself (`emesene/Info.py`) and match the release tag.

## Team roles

| Role | Members |
|---|---|
| Authors (committers) | [Ramón (@rdarkstar)](https://github.com/rdarkstar) |
| Reviewers | [Ramón (@rdarkstar)](https://github.com/rdarkstar) |
| Approvers | [Ramón (@rdarkstar)](https://github.com/rdarkstar) |

Changes from other contributors are reviewed by a reviewer before they are
merged. All team members use multi-factor authentication on GitHub and
SignPath.

## Privacy

See the [privacy policy](PRIVACY.md). In short: this program will not
transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it.

## Reporting a problem

If you find a signed file that you think does not come from this project, or
any other problem with signed releases, please
[open an issue](https://github.com/rdarkstar/ChacMool/issues).

---

## Español

Firma de código gratuita proporcionada por [SignPath.io](https://about.signpath.io/),
certificado de [SignPath Foundation](https://signpath.org/).

> **Estado:** la solicitud al programa de código abierto de SignPath
> Foundation ya se envió. Mientras no se apruebe, las descargas para Windows
> no van firmadas.

**Qué se firma:** solo el paquete portable de Windows publicado en la
[página de lanzamientos](https://github.com/rdarkstar/ChacMool/releases); con
el certificado del proyecto se firman los archivos que se construyen a partir
de este repositorio, como el lanzador `Chac Mool.exe`. Los componentes de
terceros incluidos (Python, GTK y demás bibliotecas de MSYS2) se distribuyen
tal como los publican sus proyectos.

**Cómo se construye:** GitHub Actions arma cada paquete, en servidores de
GitHub, a partir del código público de este repositorio. Solo se mandan a
firmar las versiones con etiqueta (`v*`) y cada firma la aprueba a mano un
aprobador. El nombre y la versión del producto salen del propio programa.

**Funciones:** autor, revisor y aprobador: Ramón (@rdarkstar). Los cambios de
otras personas los revisa un revisor antes de integrarlos. Todo el equipo usa
verificación en dos pasos en GitHub y en SignPath.

**Privacidad:** ver la [política de privacidad](PRIVACY.md).

**Problemas:** si encuentras un archivo firmado que no parece venir de este
proyecto, [abre un reporte](https://github.com/rdarkstar/ChacMool/issues).
