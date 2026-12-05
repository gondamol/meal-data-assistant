# MEAL indicator dashboard (R Shiny)
#
# Reads CSV snapshots of the dbt warehouse marts (shiny/data/, written by
# scripts/export_for_shiny.py) and shows each indicator against target by quarter and place,
# which sub-counties need follow-up, and what the cleaning rules removed.
#
#   Rscript -e 'shiny::runApp("shiny")'
#
# Synthetic programme data. Rates are computed in the warehouse from summed numerators and
# denominators; this app only displays them.

library(shiny)
library(bslib)
library(dplyr)
library(ggplot2)
library(readr)
library(DT)

data_dir <- "data"
iv <- read_csv(file.path(data_dir, "indicator_values.csv"), show_col_types = FALSE,
               col_types = cols(.default = col_character(), numerator = col_double(),
                                denominator = col_double(), value = col_double(),
                                target = col_double()))
iv <- iv |> mutate(target_met = case_when(target_met == "True" ~ TRUE,
                                          target_met == "False" ~ FALSE,
                                          TRUE ~ NA))
dq <- read_csv(file.path(data_dir, "dq_issues.csv"), show_col_types = FALSE)
defs <- read_csv(file.path(data_dir, "indicators.csv"), show_col_types = FALSE)

periods <- sort(unique(iv$period))
latest <- max(periods)
ind_choices <- setNames(defs$indicator_id, defs$name)
accent <- "#1f5f8b"; miss <- "#b3541e"; ok <- "#2e7d4f"

# unit may be one value or a column; recycle it to the length of v before choosing a format.
fmt_value <- function(v, unit) {
  unit <- rep_len(unit, length(v))
  out <- ifelse(unit == "percent", sprintf("%.1f%%", v), format(round(v), big.mark = ",", trim = TRUE))
  ifelse(is.na(v), "n/a", out)
}

ui <- page_navbar(
  title = "MEAL indicator dashboard",
  theme = bs_theme(version = 5, primary = accent, base_font = font_collection("system-ui", "sans-serif")),
  nav_panel(
    "Indicators",
    layout_sidebar(
      sidebar = sidebar(
        width = 300,
        selectInput("ind", "Indicator", ind_choices, selected = "IND04"),
        radioButtons("level", "Level", c("Programme" = "programme", "County" = "county",
                                          "Sub-county" = "sub_county"), selected = "county"),
        uiOutput("place_ui"),
        helpText("Synthetic data: the 'Mama na Mtoto' programme, 2025-Q1 to 2026-Q3."),
        uiOutput("definition")
      ),
      layout_columns(
        col_widths = c(4, 4, 4),
        value_box("Programme, latest quarter", textOutput("vb_value"), p(textOutput("vb_sub"))),
        value_box("Change since last quarter", textOutput("vb_change"), p(textOutput("vb_change_sub"))),
        value_box("Sub-counties below target", textOutput("vb_below"), p(paste("in", latest)))
      ),
      card(card_header("By quarter"), plotOutput("trend", height = "340px")),
      card(card_header(textOutput("table_title")), DTOutput("table"))
    )
  ),
  nav_panel(
    "Follow-up list",
    card(
      card_header(paste("Sub-counties below target in", latest)),
      p("Every indicator with a target, sorted by the gap. Rates with fewer than 20 in the",
        "denominator are flagged as unstable."),
      DTOutput("followup")
    )
  ),
  nav_panel(
    "Data quality",
    card(
      card_header("What the cleaning rules found (rows affected, all quarters)"),
      p("Raw exports are cleaned in dbt before any indicator is computed. Each rule and the",
        "rows it touched are logged in the warehouse table dq_issues."),
      plotOutput("dq_plot", height = "300px"),
      DTOutput("dq_table")
    )
  ),
  nav_spacer(),
  nav_item(tags$a("Code", href = "https://github.com/gondamol/meal-data-assistant", target = "_blank")),
  nav_item(tags$a("dbt docs", href = "https://gondamol.github.io/projects/ai-applications/meal-data-assistant/dbt-docs/", target = "_blank"))
)

server <- function(input, output, session) {
  unit <- reactive(defs$unit[defs$indicator_id == input$ind])

  output$place_ui <- renderUI({
    places <- iv |> filter(level == input$level) |> distinct(place) |> pull(place) |> sort()
    if (input$level == "programme") return(NULL)
    checkboxGroupInput("places", "Places", places, selected = places)
  })

  output$definition <- renderUI({
    d <- defs |> filter(indicator_id == input$ind)
    tagList(tags$hr(), tags$strong(d$name), p(d$definition),
            if (!is.na(d$denominator)) p(tags$em("Denominator: "), d$denominator))
  })

  selected <- reactive({
    out <- iv |> filter(indicator_id == input$ind, level == input$level)
    if (input$level != "programme" && !is.null(input$places)) out <- out |> filter(place %in% input$places)
    out
  })

  prog <- reactive(iv |> filter(indicator_id == input$ind, level == "programme") |> arrange(period))

  output$vb_value <- renderText({
    r <- prog() |> filter(period == latest)
    fmt_value(r$value, unit())
  })
  output$vb_sub <- renderText({
    r <- prog() |> filter(period == latest)
    if (is.na(r$target)) paste(latest, "· no target") else
      paste(latest, "· target", fmt_value(r$target, unit()), if (isTRUE(r$target_met)) "(met)" else "(not met)")
  })
  output$vb_change <- renderText({
    p <- prog(); n <- nrow(p)
    d <- p$value[n] - p$value[n - 1]
    if (unit() == "percent") sprintf("%+.1f points", d) else sprintf("%+s", format(round(d), big.mark = ","))
  })
  output$vb_change_sub <- renderText(paste(periods[length(periods) - 1], "to", latest))
  output$vb_below <- renderText({
    n <- iv |> filter(indicator_id == input$ind, level == "sub_county", period == latest,
                      target_met == FALSE) |> nrow()
    if (all(is.na(prog()$target))) "no target" else as.character(n)
  })

  output$trend <- renderPlot({
    d <- selected()
    g <- ggplot(d, aes(period, value, group = place, colour = place)) +
      geom_line(linewidth = 0.9) + geom_point(size = 2) +
      labs(x = NULL, y = if (unit() == "percent") "Percent" else "Count", colour = NULL) +
      theme_minimal(base_size = 13) +
      theme(legend.position = "bottom", panel.grid.minor = element_blank())
    if (any(!is.na(d$target)) && unit() == "percent") {
      g <- g + geom_hline(yintercept = max(d$target, na.rm = TRUE), linetype = "dashed", colour = "grey40") +
        annotate("text", x = periods[1], y = max(d$target, na.rm = TRUE), label = "target",
                 vjust = -0.5, hjust = 0, colour = "grey40", size = 3.5)
    }
    g
  })

  output$table_title <- renderText(paste("Values,", names(ind_choices)[ind_choices == input$ind]))
  output$table <- renderDT({
    selected() |>
      transmute(Quarter = period, Place = place, Numerator = numerator, Denominator = denominator,
                Value = fmt_value(value, unit()), Target = fmt_value(target, unit()),
                Met = case_when(target_met ~ "yes", !target_met ~ "no", TRUE ~ "")) |>
      arrange(desc(Quarter), Place) |>
      datatable(rownames = FALSE, options = list(pageLength = 9, dom = "tip"))
  })

  output$followup <- renderDT({
    iv |>
      filter(level == "sub_county", period == latest, target_met == FALSE) |>
      left_join(defs |> select(indicator_id, unit_def = unit), by = "indicator_id") |>
      mutate(gap = value - target,
             Unstable = ifelse(!is.na(denominator) & denominator < 20, "yes (n < 20)", "")) |>
      arrange(indicator_id, gap) |>
      transmute(Indicator = indicator, `Sub-county` = place, County = county,
                Value = fmt_value(value, unit_def), Target = fmt_value(target, unit_def),
                Gap = ifelse(unit_def == "percent", sprintf("%.1f points", gap),
                             format(round(gap), trim = TRUE)),
                Unstable) |>
      datatable(rownames = FALSE, options = list(pageLength = 15, dom = "tip"))
  })

  output$dq_plot <- renderPlot({
    ggplot(dq, aes(reorder(rule, rows_affected), rows_affected)) +
      geom_col(fill = accent, width = 0.65) + coord_flip() +
      geom_text(aes(label = rows_affected), hjust = -0.2, size = 4) +
      labs(x = NULL, y = "Rows affected") + expand_limits(y = max(dq$rows_affected) * 1.12) +
      theme_minimal(base_size = 13) + theme(panel.grid.major.y = element_blank())
  })
  output$dq_table <- renderDT(
    dq |> transmute(Rule = rule, Table = table_name, Rows = rows_affected, Action = action) |>
      datatable(rownames = FALSE, options = list(dom = "t"))
  )
}

shinyApp(ui, server)
