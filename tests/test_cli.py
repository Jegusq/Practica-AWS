"""El subcomando `all` encadena scrape/extract/migrate/load con el mismo Namespace: debe definir
todas las opciones que leen esos pasos."""

from kid.cli import build_parser
from kid.config import Settings


def _settings() -> Settings:
    return Settings(
        region="eu-west-3",
        bucket="b",
        model_id="m",
        db_cluster_arn=None,
        db_secret_arn=None,
        db_name="kid",
        db_dsn=None,
        contact="c",
    )


def test_all_define_las_opciones_de_cada_paso():
    parser = build_parser(_settings())
    args = parser.parse_args(["all"])
    for paso in ("scrape", "extract", "load"):
        paso_args = parser.parse_args([paso])
        faltan = set(vars(paso_args)) - set(vars(args)) - {"command", "dry_run"}
        assert not faltan, f"'all' no define {faltan}, que usa '{paso}'"
    assert args.force is False
    assert parser.parse_args(["all", "--force"]).force is True
