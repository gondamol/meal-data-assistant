# Deploy the dashboard to shinyapps.io.
#
# One-time setup, in your own R session (the token comes from shinyapps.io -> Account -> Tokens;
# never commit it):
#   rsconnect::setAccountInfo(name = "<account>", token = "<token>", secret = "<secret>")
#
# Then, from the repository root:
#   uv run python scripts/export_for_shiny.py     # refresh shiny/data/*.csv from the warehouse
#   Rscript shiny/deploy.R
rsconnect::deployApp(
  appDir = "shiny",
  appFiles = c("app.R", "data/indicator_values.csv", "data/dq_issues.csv", "data/indicators.csv"),
  appName = "meal-indicator-dashboard",
  appTitle = "MEAL indicator dashboard",
  forceUpdate = TRUE
)
