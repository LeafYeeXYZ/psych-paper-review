# 从仓库根目录执行 Rscript --vanilla tests/test_matrix.R。只使用合成数据。
source("tools/check_matrix.R", encoding = "UTF-8")

pearson <- c("--same-sample-pearson", "examples/correlations.csv")
ols <- c("--same-model-ols", "examples/coefficients.csv")
fixture <- function(lines) {
  path <- tempfile(fileext = ".csv")
  writeLines(lines, path)
  path
}
replace_file <- function(option, lines) c(option[1], fixture(lines))
reject <- function(args, pattern) {
  msg <- tryCatch({ check_matrix(args); "" }, error = conditionMessage)
  stopifnot(grepl(pattern, msg, fixed = TRUE))
}

# 变量 X2 的零阶相关为正而标准化系数为负，方程仍成立。
ok <- check_matrix(c(pearson, ols))
stopifnot(all(ok$status == "not_ruled_out"), nrow(ok) == 4L,
          all(abs(ok$bound - c(.01, .014025, .015525, .01095)) < 1e-12))
rc <- readLines(pearson[2])
bc <- readLines(ols[2])
edited <- function(lines) check_matrix(c(pearson, replace_file(ols, lines)))
stopifnot(identical(ok, edited(bc[c(1, 4, 2, 3)])),
          edited(sub(".17", ".18", bc, fixed = TRUE))$status[4] == "not_ruled_out",
          edited(sub(".17", ".19", bc, fixed = TRUE))$status[4] == "incompatible",
          edited(sub("-.20", ".20", bc, fixed = TRUE))$status[3] == "incompatible")

# 0.71 是 1/√2 的合理舍入，0.710 在同一表中则超出谱误差界。
near <- c("analysis_id,variable,A,B,C", "S,A,1,.71,.71", "S,B,.71,1,.00", "S,C,.71,.00,1")
coarse <- check_matrix(replace_file(pearson, near))
fine <- check_matrix(replace_file(pearson, gsub("[.]([0-9]{2})", ".\\10", near)))
stopifnot(coarse$value < 0, coarse$status == "not_ruled_out",
          fine$status == "incompatible", abs(fine$bound - .001) < 1e-12)

# 因变量列在首位，单个预测变量，完全相关。零特征值允许。
singular <- replace_file(pearson, c("analysis_id,variable,Y,A", "T,Y,1,1.00", "T,A,1.00,1"))
single <- replace_file(ols, c("analysis_id,outcome,term,estimate", "T,Y,A,1.00", "T,Y,R2,1.00"))
stopifnot(all(check_matrix(c(singular, single))$status == "not_ruled_out"))

reject(pearson[2], "用法")
reject(c(pearson, ols[2]), "用法")
reject(c(pearson, single), "analysis_id")
reject(replace_file(pearson, c(rc[1:3], sub("EX-OLS-01", "S", rc[4]))), "analysis_id")
reject(replace_file(pearson, sub("X1,1,.60", "X1,1,.6", rc, fixed = TRUE)), "对称")
reject(replace_file(pearson, sub("X1,1,.60", "X1,0,.60", rc, fixed = TRUE)), "对角线")
reject(replace_file(pearson, gsub(".60", "1.1", rc, fixed = TRUE)), "[-1,1]")
reject(replace_file(pearson, sub(".60", "NA", rc, fixed = TRUE)), "十进制")
reject(c(pearson, replace_file(ols, bc[-2])), "全部")
reject(c(pearson, replace_file(ols, sub("Y,X1", "X2,X1", bc))), "因变量")
reject(c(pearson, replace_file(ols, sub(".17", "-.17", bc, fixed = TRUE))), "R²")
cat("check_matrix OK\n")
