#!/usr/bin/env Rscript
# Rscript --vanilla tools/check_matrix.R --same-sample-pearson examples/correlations.csv
# 加上 --same-model-ols examples/coefficients.csv 可核对标准化回归。
usage <- "用法：Rscript --vanilla tools/check_matrix.R --same-sample-pearson 相关表.csv [--same-model-ols 系数表.csv]

标志代表已经确认以下条件。条件不清楚时，请暂停相应检查。
  --same-sample-pearson   完整同一批观测、未加权、普通 Pearson 相关。
                         逐对删除、拼接多个子样本、潜变量相关等不适用。
  --same-model-ols        同批观测及变量、含截距、无权重的普通最小二乘。
                         须包含全部预测变量的标准化 β 和未调整 R²。
每个分析独立编号。相关表为 analysis_id,variable,各变量名（按行顺序）。
系数表为 analysis_id,outcome,term,estimate。term 取预测变量名及 R2。
两表都按就近舍入，保留小数尾零。变量名 R2 为保留字。

输出中 value 为最小特征值或等式左侧减右侧的残差。bound 为舍入误差上界，
tolerance 为数值容差。仅最小特征值小于 -(bound+tolerance) 或残差绝对值
大于 bound+tolerance 时记 incompatible。not_ruled_out 仅代表此项未排除，
不保证各约束有共同解。请回查原表、样本和模型设定，不据此推断原因。"

require_input <- function(ok, message) {
  if (!isTRUE(ok)) stop(message, call. = FALSE)
}

read_table <- function(path) {
  d <- read.csv(path, fileEncoding = "UTF-8-BOM", colClasses = "character",
                check.names = FALSE, na.strings = character(), row.names = NULL,
                fill = FALSE, strip.white = TRUE)
  require_input(nrow(d) > 0 && !anyDuplicated(names(d)) &&
                !anyNA(d) && all(nzchar(trimws(as.matrix(d)))), "列名重复或存在空值")
  require_input(names(d)[1] == "analysis_id" && length(unique(d$analysis_id)) == 1,
                "首列须为唯一且一致的 analysis_id")
  d
}

# 保留原精度。区间含两个端点，避免把半单位处的舍入惯例差异当成矛盾。
half_unit <- function(x) {
  require_input(all(grepl("^[+-]?([0-9]{1,12}([.][0-9]{1,12})?|[.][0-9]{1,12})$", x)),
                "仅接受普通十进制数字，整数部分与小数部分各至多 12 位")
  0.5 * 10^(-nchar(sub("^[^.]*[.]?", "", x)))
}

check_matrix <- function(args) {
  require_input(length(args) %in% c(2, 4) && args[1] == "--same-sample-pearson" &&
                  (length(args) == 2 || args[3] == "--same-model-ols"), usage)
  d <- read_table(args[2])
  id <- d$analysis_id[1]
  vars <- d$variable
  n <- nrow(d)
  require_input(n >= 2 && !("R2" %in% vars) &&
                  identical(names(d), c("analysis_id", "variable", vars)),
                "需要完整方阵，行列变量应同序且不得使用保留字 R2")
  raw <- as.matrix(d[-(1:2)])
  E <- matrix(half_unit(raw), n)
  R <- matrix(as.numeric(raw), n)
  require_input(all(abs(R) <= 1) && all(diag(R) == 1), "相关须在 [-1,1] 内，对角线须为 1")
  require_input(all(R == t(R)) && all(E == t(E)), "相关数值与精度均须对称")
  diag(E) <- 0

  # 同样本相关矩阵半正定。Weyl 界下，对称扰动的谱范数不超过最大绝对行和。
  lambda <- min(eigen(R, symmetric = TRUE, only.values = TRUE)$values)
  limit <- max(rowSums(E))
  tol <- 64 * .Machine$double.eps * n^2
  status <- function(bad) ifelse(bad, "incompatible", "not_ruled_out")
  result <- data.frame(analysis_id = id, check = "PSD", term = "lambda_min",
                       value = lambda, bound = limit, tolerance = tol,
                       status = status(lambda < -limit - tol))
  if (length(args) == 2) return(result)

  cf <- read_table(args[4])
  require_input(identical(names(cf), c("analysis_id", "outcome", "term", "estimate")) &&
                  cf$analysis_id[1] == id, "系数表列名有误或 analysis_id 不一致")
  y <- match(unique(cf$outcome), vars)
  require_input(length(y) == 1 && !is.na(y), "须指定一个矩阵中的因变量")
  terms <- c(vars[-y], "R2")
  require_input(!anyDuplicated(cf$term) && setequal(terms, cf$term),
                "系数表须含全部其余变量及 R2，每项恰好一行")
  estimates <- cf$estimate[match(terms, cf$term)]
  error <- half_unit(estimates)
  est <- as.numeric(estimates)
  require_input(est[n] >= 0 && est[n] <= 1, "未调整 R² 须在 [0,1] 内")

  # 先验算 Rxx β = rxy，再验算 rxyᵀ β = R²。无需对接近奇异的矩阵求逆。
  order_rows <- c(seq_len(n)[-y], y)
  A <- R[order_rows, -y, drop = FALSE]
  dA <- E[order_rows, -y, drop = FALSE]
  b <- est[-n]
  db <- error[-n]
  rhs <- c(R[-y, y], est[n])
  drhs <- c(E[-y, y], error[n])
  residual <- drop(A %*% b) - rhs
  # |Δ(ab)| ≤ |a|Δb + Δa(|b|+Δb)。逐行必要条件，允许误差相关。
  bound <- drop(abs(A) %*% db + dA %*% (abs(b) + db)) + drhs
  tolerance <- tol * (1 + drop(abs(A) %*% abs(b)) + abs(rhs))
  rbind(result, data.frame(analysis_id = id, check = "OLS", term = terms,
                           value = residual, bound = bound, tolerance = tolerance,
                           status = status(abs(residual) > bound + tolerance)))
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  if (identical(args, "--help")) {
    cat(usage, "\n")
  } else {
    write.csv(check_matrix(args), row.names = FALSE)
  }
}
