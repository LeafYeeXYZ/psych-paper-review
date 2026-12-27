source("tools/check_p.R", encoding = "UTF-8")

res <- check_file("examples/p-values.csv")
stopifnot(
  identical(res$status, c("compatible", "compatible", "incompatible", "compatible",
                          "compatible", "skip", "skip")),
  res$stat[1] == "-2.00", res$p[4] == ".010",
  res$p_min[1] < 0.05926554, res$p_max[1] > 0.05926554,
  res$p_min[2] < 0.02683208, res$p_max[2] > 0.02683208,
  res$p_min[3] > .021, res$p_max[3] < .022,
  res$p_min[4] < .01, res$p_max[4] > .01,
  res$p_min[5] < .05, res$p_max[5] > .05,
  all(nzchar(res$reason)), all(is.na(res$p_min[6:7]))
)

probe <- function(i = 5, ...) check_one(modifyList(as.list(res[i, fields]), list(...)))
stopifnot(
  # 统计量与 p 各自的末位都会影响判断。
  probe(stat = "1.96", op = ">", p = ".05")$status == "compatible",
  probe(stat = "1.96000", op = ">", p = ".05")$status == "incompatible",
  probe(stat = "1.96000", op = "=", p = ".050")$status == "compatible",
  probe(stat = "1.96000", op = "=", p = ".050000")$status == "incompatible",
  probe(stat = "−1.96", op = "≤")$status == "compatible",
  probe(stat = "-1.96", op = "≥")$status == "compatible",
  probe(stat = "0.00", op = "=", p = "1.000")$p_max == 1,
  probe(stat = "4.50", op = "<", p = ".000")$status == "incompatible",
  probe(stat = "4.50", op = "=", p = ".000")$status == "compatible",
  probe(stat = "10.00", op = "<=", p = ".000")$status == "incompatible",
  probe(2, stat = "-.35")$p_min == res$p_min[2],
  probe(2, stat = "1.00", op = "<", p = ".001")$status == "compatible"
)

skipped <- list(
  probe(tail = "right"), probe(tail = ""), probe(test = "unknown"),
  probe(adjustment = ""), probe(op = "~"), probe(p = "1.2"), probe(p = ""),
  probe(stat = "1e-3"), probe(stat = "5000"), probe(location = "  "),
  probe(df1 = "1"), probe(1, df1 = ""), probe(2, stat = "-1.01"),
  probe(3, df2 = ""), probe(3, stat = "-0.1"), probe(4, df1 = "0")
)
stopifnot(all(vapply(skipped, function(x) x$status == "skip" && nzchar(x$reason), logical(1))))

expect_bad_file <- function(rows) {
  path <- tempfile(fileext = ".csv")
  on.exit(unlink(path))
  write.csv(rows, path, row.names = FALSE)
  stopifnot(inherits(try(check_file(path), silent = TRUE), "try-error"))
}
expect_bad_file(res[c(1, 1), fields])
expect_bad_file(res[1, setdiff(fields, "df2")])
expect_bad_file(res[0, fields])
cat("check_p 复算与跳过条件测试通过\n")
