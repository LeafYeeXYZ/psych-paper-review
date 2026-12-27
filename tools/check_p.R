#!/usr/bin/env Rscript
# 仅处理确认的常规检验。保留原样数字串，以末位精度界定舍入区间。
fields <- c("id", "location", "test", "stat", "df1", "df2", "tail", "adjustment", "op", "p")

half_unit <- function(s) {
  places <- if (grepl(".", s, fixed = TRUE)) nchar(sub("^[^.]*[.]", "", s)) else 0
  0.5 * 10^(-places)
}

check_one <- function(row) {
  row <- lapply(row, trimws)
  skip <- function(reason) {
    data.frame(p_min = NA_real_, p_max = NA_real_, status = "skip", reason = reason)
  }
  if (!nzchar(row$location)) return(skip("缺少原文定位"))
  test <- row$test
  if (!test %in% c("t", "r", "z", "F", "chisq")) return(skip("不支持该检验"))
  two <- test %in% c("t", "r", "z")
  expected <- if (two) "two" else "right"
  if (row$tail != expected) return(skip("尾侧未知或不适用"))
  if (row$adjustment != "none") return(skip("校正情况未知或已校正"))

  # r 输入精确的 n − 2。分数自由度可能已被舍入，此处不推断。
  dfs <- c(row$df1, row$df2)
  needed <- switch(test, z = 0L, F = 2L, 1L)
  if (!identical(nzchar(dfs), seq_along(dfs) <= needed) ||
      any(!grepl("^[1-9][0-9]{0,14}$", dfs[nzchar(dfs)]))) {
    return(skip("自由度缺失、多余或非精确正整数"))
  }
  df <- as.numeric(dfs[nzchar(dfs)])
  stat <- sub("^−", "-", row$stat)
  decimal <- "^[+-]?([0-9]+|[0-9]*[.][0-9]+)$"
  if (!all(grepl(decimal, c(stat, row$p)))) return(skip("需要原文十进制数值"))
  x <- as.numeric(stat)
  p <- as.numeric(row$p)
  op <- switch(row$op, "≤" = "<=", "≥" = ">=", row$op)
  if (!op %in% c("=", "<", ">", "<=", ">=")) return(skip("p 比较符未知"))
  if (!is.finite(x) || p < 0 || p > 1 || (!two && x < 0) || (test == "r" && abs(x) > 1)) {
    return(skip("统计量或 p 超出范围"))
  }
  dx <- half_unit(stat)
  dp <- half_unit(row$p)
  if (dx <= 8 * .Machine$double.eps * max(1, abs(x)) || dp <= 8 * .Machine$double.eps) {
    return(skip("原文精度过高，需高精度复算"))
  }

  # 双侧统计量跨零时，最小绝对值是 0。各检验的 p 随下列幅度递减。
  magnitude <- c(abs(x) + dx, max(0, abs(x) - dx))
  if (test == "r") magnitude <- pmin(1, magnitude)
  bounds <- switch(test,
    t = 2 * pt(-magnitude, df[1]),
    r = 2 * pt(-magnitude * sqrt(df[1] / (1 - magnitude^2)), df[1]),
    z = 2 * pnorm(-magnitude),
    F = pf(magnitude, df[1], df[2], lower.tail = FALSE),
    chisq = pchisq(magnitude, df[1], lower.tail = FALSE)
  )
  if (any(!is.finite(bounds)) || bounds[1] > bounds[2] ||
      (bounds[1] == 0 && !(test == "r" && magnitude[1] == 1)) ||
      (bounds[2] == 1 && magnitude[2] > 0)) {
    return(skip("尾概率触及浮点精度限制"))
  }
  lo <- bounds[1]
  hi <- bounds[2]
  # 等号的两个舍入端点均保留。不等号右边是阈值，无需再加减半个末位。
  gap <- switch(op,
    "=" = max(lo - (p + dp), (p - dp) - hi),
    "<" = , "<=" = lo - p,
    ">" = , ">=" = p - hi
  )
  # 按相关边界的量级容错，否则很小的正 p 也会被错当成 0。
  edge <- switch(op, "=" = max(hi, dp), "<" = , "<=" = lo, hi)
  tol <- 64 * .Machine$double.eps * max(edge, p)
  if (gap > tol || (op == "<" && p == 0) || (op == ">" && p == 1)) {
    status <- "incompatible"
    reason <- "在所填条件下区间不相交，请回看原文和模型"
  } else if (op %in% c("<", ">") && abs(gap) <= tol) {
    status <- "skip"
    reason <- "严格不等号紧邻数值边界，需高精度复算"
  } else {
    status <- "compatible"
    reason <- "舍入范围内可能相容"
  }
  data.frame(p_min = lo, p_max = hi, status = status, reason = reason)
}

check_file <- function(path) {
  rows <- read.csv(path, fileEncoding = "UTF-8-BOM", colClasses = "character",
                   na.strings = character(), check.names = FALSE, fill = FALSE,
                   row.names = NULL)
  if (!identical(sort(names(rows)), sort(fields)) || nrow(rows) == 0L) {
    stop("请使用 examples/p-values.csv 的全部列，并至少提供一条记录")
  }
  ids <- trimws(rows$id)
  if (any(!nzchar(ids)) || anyDuplicated(ids)) stop("id 必须非空且唯一")
  results <- lapply(seq_len(nrow(rows)), function(i) check_one(rows[i, ]))
  cbind(rows, do.call(rbind, results))
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) != 1L) stop("用法 Rscript --vanilla tools/check_p.R 输入.csv")
  write.csv(check_file(args[1]), stdout(), row.names = FALSE, na = "")
}
