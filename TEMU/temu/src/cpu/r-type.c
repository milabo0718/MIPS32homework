#include "helper.h"
#include "monitor.h"
#include "reg.h"

extern uint32_t instr;
extern char assembly[80];

/* Read both sources before the destination can overwrite either one. */
static void decode_r_type(uint32_t instr) {

	op_src1->type = OP_TYPE_REG;
	op_src1->reg = (instr & RS_MASK) >> (RT_SIZE + IMM_SIZE);
	op_src1->val = reg_w(op_src1->reg);
	
	op_src2->type = OP_TYPE_REG;
	op_src2->reg = (instr & RT_MASK) >> (RD_SIZE + SHAMT_SIZE + FUNC_SIZE);
	op_src2->val = reg_w(op_src2->reg);

	op_dest->type = OP_TYPE_REG;
	op_dest->reg = (instr & RD_MASK) >> (SHAMT_SIZE + FUNC_SIZE);
}

static void write_alu_result(const char *name, uint32_t value) {
	reg_write(op_dest->reg, value);
	print_asm("%-5s %s,   %s,   %s", name, REG_NAME(op_dest->reg),
	          REG_NAME(op_src1->reg), REG_NAME(op_src2->reg));
}

make_helper(and) {
	decode_r_type(instr);
	write_alu_result("and", op_src1->val & op_src2->val);
}

make_helper(or) {
	decode_r_type(instr);
	write_alu_result("or", op_src1->val | op_src2->val);
}

make_helper(xor) {
	decode_r_type(instr);
	write_alu_result("xor", op_src1->val ^ op_src2->val);
}

/* MiniMIPS32_Lite uses wrapping 32-bit addition for both variants. */
make_helper(add) {
	decode_r_type(instr);
	write_alu_result("add", op_src1->val + op_src2->val);
}

make_helper(addu) {
	decode_r_type(instr);
	write_alu_result("addu", op_src1->val + op_src2->val);
}

